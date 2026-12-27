# Linux GPU / 着色器验证记录（UMB-L23）

## 结论（无头与软件 GL 环境可验证部分）

项目提供 `scripts/linux/verify_gpu.sh` 与编辑器入口
`MBToolset → Diagnostics → Run GPU / Shader Verification`（`MBGraphicsVerification.RunBatch`）。
脚本用 **Xvfb + Mesa llvmpipe（OpenGL Core）** 以**非 `-nographics`** 模式启动 Unity 6000.6.12f1，
实际加载并编译着色器、创建 ComputeShader 并 Dispatch kernel，结果写入
`Logs/gpu-verification.json`（完整过程见 `Logs/linux-gpu.log`）。

最近一次运行结果（2026-12-27，Linux 主机，OpenGLCore / llvmpipe LLVM 17.0.6 / OpenGL 4.5 Core Mesa 24.3）：

| 检查项 | 结果 |
|---|---|
| 图形设备非 Null、支持 Compute Shader | PASS（`OpenGLCore \| llvmpipe (LLVM 17.0.6, 256 bits) \| compute=True`） |
| 10 个内置管线 `.shader` 全部编译无错 | PASS（`MB_Standard`、`MB_Additive`、`MB_Cutout`、`MB_Transparent`、4 个粒子 shader、`Water.shader`、2 个 `Terrain-PlanarOverlay` shader） |
| `HatchlingErosion.compute`：加载、`CSErosion` kernel、32×32 合成高度图 Dispatch | PASS（`maxDelta=0.112055`，输出有限且在范围内） |
| `TintComposite.compute`：加载、`CompositeAll`/`CompositeRegion` kernel、8×8 RenderTexture 读写与 Dispatch | PASS（读回 `(0.502, 0.251, 0.749)`，期望 `(0.500, 0.250, 0.750)`，`maxDiff=0.0020`） |

验证过程中发现并修复了一个 Linux/OpenGL 下的真实着色器问题：`TintComposite.compute` 原先用
`SamplerState sampler_Layer0` 给 `_Layer0`…`_Layer7` 8 个纹理共用采样器，Unity 的 OpenGL Core
编译器报告 `Unrecognized sampler 'sampler_layer0'`，导致 kernel 无效、合成输出全黑。已改为 Unity
支持的内联采样器 `SamplerState linear_clamp_sampler`（与 Unity 内置 compute shader 用法一致），
D3D 与 OpenGL 均可用，Dispatch 读回像素正确。

## 真实高度图 Compute 数据级补充（真实 Mod 回归）

`MBRealModRegression.RunComputeBatch` 在 Xvfb + Mesa llvmpipe（OpenGLCore，非 `-nographics`）
上使用真实 Native 场景 `TerrainGenerator` 高度图与真实 `tlt_green`/`tlt_rock` 图层验证：

- `scn_village_1`（178×178）：`HatchlingErosion` `CSErosion` Dispatch 通过
  （`maxAbsDelta=8.706467`、`meanAbsDelta=1.490604`、变化像素比例 1.0）；`TintComposite`
  `CompositeAll` 通过（与模拟 `linear_clamp_sampler` 双线性采样的 CPU 参考对比
  `maxDiff=0.0069`，超差像素 0）。
- `scn_four_ways_inn`（107×107）：Erosion `maxAbsDelta=5.194994`；Tint `maxDiff=0.0065`，
  超差像素 0。
- 详细记录与日志路径见 `docs/linux/real-mod-regression.md`。桌面物理 GPU 下的真实 Terrain
  预览/截图仍需按 `desktop-gui-acceptance.md` 第 6 步人工补验。

## 验证边界与未覆盖项

1. **软件光栅化 ≠ 物理 GPU**：本次 GPU 验证在 llvmpipe（Mesa 软件 OpenGL）上完成，验证的是
   GLSL/ComputeShader 编译与数值路径，不代表物理 GPU 驱动的性能或视觉完全一致。
   - 发布前建议在带物理 GPU 的 Linux 桌面运行一次：
     `MB_GPU_USE_HARDWARE=1 MB_USE_EXISTING_DISPLAY=1 bash scripts/linux/verify_gpu.sh`
     （或在 Unity 编辑器菜单执行 `MBToolset → Diagnostics → Run GPU / Shader Verification`）。
2. **Vulkan 未单独验证**：脚本固定 `-force-glcore`；如发行目标要求 Vulkan，可在桌面用
   `Unity -force-vulkan` 重新运行同一编辑器入口并记录 `Logs/gpu-verification.json`。
3. **`-nographics` 不覆盖的项目**（已在代码中给出降级提示并记录）：
   - surface shader / compute shader 的设备端编译与执行；
   - `TerrainErosionProcessor` 对真实 `Terrain` 的侵蚀与 `TintTab` 预览的 RenderTexture 合成；
   - 场景视图、材质预览、地形 Splatmap/Tint 视觉渲染与截图。
   - 无 GPU/Null 设备时：`MBGpuSupport.SupportsComputeShaders` 为 false，
     `TerrainErosionProcessor` 记录警告（包含原因与文档指引）并原样返回高度图；
     `ErosionTab`/`TintTab` 显示 `HelpBox` 警告；`TintTab.LoadComputeShader` 禁用 GPU 合成但保留
     图层编辑与 PPM bake。`MBLinuxRobustnessTests.ComputeShaders_WithoutGpu_DegradeGracefullyWithHint`
     覆盖该降级路径。
4. **与 Windows 的关键场景截图对照尚未执行**：本机无 Windows 桌面会话/真实 GPU，无法做像素级
   截图对照。桌面验收步骤：
   1. 在 Windows 与 Linux（物理 GPU）分别用相同的合成/合法测试场景与相同相机参数截图（Game 视图 +
      Scene 视图 + 地形材质球/粒子预览）；
   2. 对比 `Water`、`Terrain-PlanarOverlay`、`MB_Standard/Transparent/Cutout/Additive` 与粒子
      shader 的视觉效果，以及 Erosion 后高度图、Tint 预览输出；
   3. 把差异（若有）与 `Logs/gpu-verification.json`、截图路径记录到发布验收记录；无未解释差异才视为通过。

## 手工验收路径

1. 桌面会话启动 Unity 6000.6.12f1 打开工程（不要加 `-nographics`）。
2. 执行 `MBToolset → Diagnostics → Run GPU / Shader Verification`，确认弹窗 PASS 与
   `Logs/gpu-verification.json` 中所有 checks 为 true。
3. 按 `docs/linux/desktop-gui-acceptance.md` 第 6 步检查场景编辑器各 tab 与 Erosion/Tint 交互。
4. 记录 GPU 型号/驱动、Unity 日志与截图。
