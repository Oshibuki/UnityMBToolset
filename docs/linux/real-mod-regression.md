# 真实 Mod 回归报告（Steam Warband / Native）

> 环境：Deepin 25（Linux x86_64），Unity 6000.6.12f1，Wine 11（仅开发期基线对照）。
> 游戏目录：`/home/chjlxxc/.local/share/Steam/steamapps/common/MountBlade Warband`
> **只读使用**；未将任何游戏资源复制进仓库或提交；派生数据写入被忽略的
> `Logs/real-mod-regression/`，回归后已清理游戏衍生副本，仅保留统计/日志/JSON 报告。
> 未修改用户验收记录 `Logs/acceptance/桌面GUI与物理GPU验收记录.md`。

## 1. 真实安装与桌面验收前置记录

### 1.1 用户桌面验收记录（只读，未改动）

`Logs/acceptance/桌面GUI与物理GPU验收记录.md` 的结论：

- GUI 主链路 PASS：预检 6 个工具全 `Available`、Warband 路径配置、Native 与合成模块
  12/12 步导入、重启持久化。
- 物理 GPU（AMD Radeon 780M，OpenGLCore）两条入口 20/20 PASS。
- 第 6 步 PARTIAL：合成场景为 Mesh Only（无 Terrain），真实地形的 Erosion/Tint 预览未触发。
- 真实模块完整 GUI 回归未做；用户未签发 GO。

本次无头/软件 GL 回归用于补齐其中**可自动化、数据级**的缺口，不替代桌面交互验收。

### 1.2 真实模块结构审计与真实 `.py` 情况

| 位置 | 结论 |
|---|---|
| `Modules/Native` | 有 `module.ini`（`module_name = Calradia`）、34 个根级 `.txt`、`SceneObj/` 537 个 `.sco`、`Resource/`（仅 Readme）、`Textures/`（仅 Readme）；**无 `Module_system/`、0 个 `.py`** |
| `Modules/Napoleonic Wars` | 仅 6 个 WSE2 着色器/配置/缓存文件（4 个 `.fxo`、`postFX.fx`、`wse2_shaders.ini`）；无 `module.ini`、`Resource/`、`SceneObj/`、`Module_system/`，**不是可导入模块** |
| `Modules/Viking Conquest` | 仅 5 个 WSE2 着色器文件（4 个 `.fxo`、`postFX.fx`）；同上，**不是可导入模块** |
| 整个 `Modules/` | **没有任何真实 `module_*.py` / `Module_system`**（Steam 只安装编译后的 `.txt` 数据）；因此无法对真实模块执行 `ms_converter` 转换或 Python 2 语法测试 |
| 全局资源 | `CommonRes/` 221 个 `.brf`；`Textures/` 1265 个 `.dds`（DXT1 1065、DXT5 184、DXT3 9、未压缩 7；约 85 个需 mip/尺寸修复）；`TexturesHD/` 等未参与导入 |

审计原始记录：`Logs/real-mod-regression/unity/module_structure.json`、`dds_audit.json`。

## 2. 逐模块/工具级验证结果

### 2.1 SCO 解包 / 重打包（Native 真实 `.sco`）

- 原生 `mab_sco_unpack` 对 `scn_village_1.sco` 解包成功（约 0.2s）；与 Wine 运行原
  `mab_sco_unpack.exe` 对比：`mission_objects.json` JSON 语义一致，`.pgm/.pfm/.ppm`
  层图像逐字节一致，`ai_mesh.obj` 跳过前 2 行生成时间戳后一致。
- 原生 `mab_sco_repack` 与 Wine 运行原 `mab_sco_repack.exe` 的重打包输出**逐字节一致**
  （`scn_village_1` 327,037 字节；与原始 335,867 字节 SCO 不同属重打包规范化，符合预期）。
- **真实回归发现（代码/资产缺陷）**：Wine 原 `mab_sco_unpack.exe` 在缺少同目录
  `python38.dll` 时直接退出（退出码 53、无输出）。迭代 5 把 `python38.dll` 当死资产删除，
  实际破坏了 Windows SCO 工具运行时依赖。已恢复
  `Assets/MBEditor/ExternalTools/MabScoTools/python38.dll`（含 `.meta`），并在
  `scripts/linux/check_release.py` 增加保留检查。
- 真实场景 C# 链路（`ScoHelpers.ExtractSco` / `MBSceneDataManager.RepackSCO`）4 个场景
  解包语义与 Wine 原 exe 一致，重打包输出与 Wine 原 exe **逐字节一致**（见第 3 节）。

### 2.2 BRF（`CommonRes` 全部真实 BRF）

- 对 221 个真实 BRF 运行原生 `brf_sync info`：220 成功；仅
  `core_physics_materials.brf`（64 字节非法文件）返回 1。Wine 原 `brf_sync.exe` 对同一
  文件同样失败，错误行为一致。
- 抽取 6 个样本（`core_physics_materials`、`shaders`、`pictures`、`churches`、
  `arabian_horses`、`snowy_houses`）对比原生与 Wine 原 `info`/`export`：JSON 语义与
  导出树全部匹配；`shaders.brf` 生成空数据 JSON。
- 真实 Native 导入产出 220 个 BRF 数据资产、8011 个 `.obj`、633 个材质；日志中唯一
  `LogError` 即该非法 BRF（与原工具行为一致）。

### 2.3 TerrainGenerator（真实 `scenes.txt` hash）

- 从 `Modules/Native/scenes.txt` 解析出 270 条带 48 位 hex 地形码的 `scn_` 场景记录，
  196 个唯一 hash 均有对应 `.sco`；原生 `TerrainGenerator` 全部 196 个 hash 成功
  （0 失败，约 10.7s），输出文件齐全。
- 13 个多样场景（含 `scn_village_1`、`scn_town_1_center`、`scn_random_scene_steppe`、
  `scn_multi_scene_18`、`scn_castle_3_exterior` 等）与 Wine 原 `TerrainGenerator.exe`
  基线对照：
  - `layers_info.txt`、`region_config.txt` 文本一致；
  - `heightmap.txt` 存在微小浮点舍入差：最大绝对差 0.0001，最大相对差约 `9.32e-6`；
  - `normals.txt`、`tlt_*.txt` 最大相对差约 `1.2e-6 .. 9.3e-6`；
  - `flora.json`（合成 flora 数据库参数）结构一致，数值差 ≤ `8e-6`。
- **代码缺陷修复**：`scripts/linux/compare_terraingen.py` 原先把 `heightmap.txt` 当严格
  文本比较，真实 hash 会误报 FAIL；已改为与 normals/tlt 相同的数值相对容差 `2e-5`
  （`layers_info.txt`/`region_config.txt` 仍严格比较），并增加脚本自检与 EditMode 测试。
- 真实 Native 无 `Module_system/flora_full.json`，`ExtractHashData` 传入缺失路径时
  按原 exe 行为回退内置默认 flora 种类；用 Wine 原 exe 以**相同默认 flora 参数**对
  `scn_four_ways_inn` 生成基线，`compare_terraingen.py` 全文件通过（含默认 flora）。

### 2.4 DDS / texconv（真实 1265 个 DDS 与 7 个未压缩 DDS）

- 7 个 fourCC=0 的真实未压缩 DDS：`bogus.dds`（16 位 B5G5R5A1）、`cursor.dds` /
  `mouse_icon.dds`（32 位 A8R8G8B8）、4 个 `skybox_*_exp.dds`（16 位 L16/R16）。
- 与 Wine 原 `texconv.exe` 基线对照（真实样本 + 合成 fixture）：
  - BC 样本 mip 修复（`pic_mb_warrior_3.dds`、`ccoop_default_class.dds`）字节一致、像素一致；
  - 未压缩 `bogus.dds`、`cursor.dds`、`mouse_icon.dds` 修复后**逐字节一致**；
  - 4 个 L16 天空盒：修复 + 转换后头/尺寸/mip 数/格式一致，像素最大差 **1 个 8-bit LSB**
    （源 L16 mip 浮点舍入 + L16→BGRA8 转换舍入，视觉无影响，已记录为已知差异）；
  - 压缩 DDS→PNG 像素一致；未压缩 `mouse_icon.dds`→PNG 修复后像素一致。
- **代码缺陷与修复**：
  1. `native/texconv/main.cpp` PNG 路径只接受 `R8G8B8A8_UNORM`，真实未压缩
     `mouse_icon.dds`（format 87 B8G8R8A8）报 `unsupported PNG source format 87`；
     已在写 PNG 前用 DirectXTex `Convert` 转为 RGBA8。
  2. 原生默认重采样/mip 生成只对 R8G8B8A8 复刻 Wine 最近邻基线，B8G8R8A8（cursor /
     mouse_icon）会走 box 滤波；已扩展到 B8G8R8A8，输出与 Wine 基线逐字节一致。
  3. `DDSPostprocessor.GetDDSFormat` 只认 DXT1/3/5，合法未压缩 DDS 被 `LogError` 误报；
     已解析 DDPF_RGB/DDPF_LUMINANCE/掩码识别未压缩格式。
  4. 真实 Native 导入时 Unity 内置 DDS 导入器拒绝 5 个未压缩纹理（4 个 L16 天空盒 +
     `bogus.dds`），报 `Unknown format` / `Unsupported ... .dds file.`，导致材质纹理缺失；
     Unity 还拒绝 RGBA 掩码顺序的 32 位 DDS（诊断实测 RGBA8 掩码报 `Unknown format`，
     BGRA8 掩码可导入）。已为 `texconv` 增加 `-f B8G8R8A8_UNORM` 转换支持，并在
     `DDSPostprocessor` 中对 Unity 不支持的旧式未压缩格式自动转换为 BGRA8 DDS。
     修复后真实 Native 导入的 Unity DDS 相关 `LogError` 从 10 降为 0（总 `LogError`
     从 11 降为 1，仅剩原始非法 BRF）。
- 新增合成 fixture（不含游戏资源）：`tests/linux/fixtures/dds/inputs/uncompressed_bgra8.dds`、
  `uncompressed_l16.dds` 及 Wine 基线 `baseline/{uncompressed_bgra8,convert_bgra8,convert_l16}/`。

## 3. Unity 内真实 Native 导入向导（Phase 1 资产链路）

通过 `MBRealModRegression.RunNativeImportBatch`（无头 `-batchmode -nographics`）执行与 GUI
向导相同的步骤方法；真实 Native 无 `Module_system`，因此只执行 Phase 1 资产阶段
（`RunAutomatedImport(..., includeDataConversion:false, includeModelPipeline:false)`）。

| 步骤 | 结果 | 统计 |
|---|---|---|
| Import Resources（`brf_sync` 导出 CommonRes） | OK | 220 个 BRF 有 `data.json`（221 中仅 64 字节非法 `core_physics_materials.brf` 失败）；8011 个 `.obj`；220 个 `MBBrfData` 资产 |
| Import Textures（复制 + `DDSPostprocessor`） | OK | 733 个 DDS 复制（733 唯一名）；85 个需修 mip/尺寸的纹理已修复，5 个旧式未压缩纹理已转换 BGRA8 |
| Create Materials | OK | 633 个材质 |
| Populate BRF Data | OK | 全部 BRF 数据填充 |
| 总计 | **PASS** | 163.3s；`logErrors=1`（仅非法 `core_physics_materials.brf`）、`logWarnings=1538`（例如 Unity FBX 无 normals 重算等既有导入警告）；`unsupportedDdsErrors=0`、`unityUnsupportedDdsErrors=0` |

报告：`Logs/real-mod-regression/unity/native-import.json`。
日志：`Logs/real-mod-regression/unity/native-import.log`。

## 4. 真实场景链路（解包 / 地形 / Repack / Props 导出）

通过 `MBRealModRegression.RunSceneBatch` 对 4 个真实 Native 场景执行：

| 场景 | 高度图尺寸 | 地形 hash | SCO 解包 | 地形提取 | Repack（C#→原生工具） | 与 Wine repack | 真实 props 导出 | 结果 |
|---|---|---|---|---|---|---|---|---|
| `scn_village_1` | 178×178 | `0x0000000030081763000589620000338e00004f2c00005cfb` | OK | OK | 327,037 字节 | **逐字节一致** | 794/794，key 全匹配 | PASS |
| `scn_town_1_center` | 107×108 | `0x000000003002498000035cd50000104100005e940000147b` | OK | OK | 89,283 字节 | **逐字节一致** | 241/241，key 全匹配 | PASS |
| `scn_four_ways_inn` | 107×107 | `0x0000000030015f2b000350d4000011a4000017ee000054af` | OK | OK | 125,404 字节 | **逐字节一致** | 428/428，key 全匹配 | PASS |
| `scn_castle_3_exterior` | 130×124 | `0x0000000030044e900003dd02000077b20000400100005697` | OK | OK | 140,852 字节 | **逐字节一致** | 173/173，key 全匹配 | PASS |

- Repack 均验证复制到模拟引擎 `SceneObj/` 目录成功。
- 真实 `mission_objects.json`（entry/prop/item/plant）重建为 Unity 实体后调用
  `MBSceneDataManager.ExportProps`，导出数量/类型/`str`/`entry_no` 与真实解包数据全匹配。
- 真实地形几何相对 Wine 基线（13 场景基线中的 4 个）：`layers_info.txt`/`region_config.txt`
  严格一致；`heightmap.txt` 最大相对差 4.33e-6；`normals.txt` ≤1.2e-6；`tlt_*.txt` ≤5e-6。
- 报告：`Logs/real-mod-regression/unity/scene-pipeline.json`；漂移统计：
  `Logs/real-mod-regression/unity/terrain_drift.json`。

## 5. 真实高度图上的 Erosion / Tint Compute 数据级验证

通过 `MBRealModRegression.RunComputeBatch` 在 Xvfb + Mesa llvmpipe（`-force-glcore`，非
`-nographics`，OpenGLCore / llvmpipe LLVM 17.0.6，compute=true）执行，使用真实
`TerrainGenerator` 高度图与真实 `tlt_green`/`tlt_rock` 图层：

| 场景 | Erosion | Tint `CompositeAll` |
|---|---|---|
| `scn_village_1`（178×178） | PASS：有限值、尺寸一致、`maxAbsDelta=8.706467`、`meanAbsDelta=1.490604`、变化像素比例 1.0（68.6ms） | PASS：与 CPU 参考（模拟 shader 的 `linear_clamp_sampler` 双线性采样 + 8-bit 量化）比较 `maxDiff=0.0069`、`meanDiff=0.001757`、超 0.02 像素 0，非白像素 31644 |
| `scn_four_ways_inn`（107×107） | PASS：`maxAbsDelta=5.194994`、`meanAbsDelta=0.692675`、变化比例 1.0（11.3ms） | PASS：`maxDiff=0.0065`、`meanDiff=0.001696`、超 0.02 像素 0，非白像素 11441 |

- 说明：`TintComposite.compute` 使用内联 `linear_clamp_sampler`（强制线性过滤）；第一次
  CPU 参考未模拟双线性采样导致误报，修正参考后通过——这同时验证了真实图层数据在
  Compute Shader 双线性采样与合成公式上的数值一致性。
- `TerrainErosionProcessor.ProcessHeightmap` 的公开 API 仅支持方形高度图数组（生产路径
  Unity Terrain 高度图始终为方形）；因此非方形真实场景（107×108、130×124）只参与
  解包/地形提取/Repack/导出，compute 使用方形真实高度图。
- 报告：`Logs/real-mod-regression/unity/compute.json`；日志：
  `Logs/real-mod-regression/unity/compute-batch.log`。

## 6. 修复清单与新增测试

代码修复（均在工作树本地提交，未 push）：

1. 恢复 `Assets/MBEditor/ExternalTools/MabScoTools/python38.dll` + `.meta`；
   `scripts/linux/check_release.py` 从死资产清单移除并新增运行时依赖检查。
2. `native/texconv/main.cpp`：PNG 输出前转换任意格式到 RGBA8；最近邻基线扩展到
   B8G8R8A8；新增 `-f R8G8B8A8_UNORM`/`B8G8R8A8_UNORM` 输出格式转换；重建原生二进制。
3. `Assets/MBEditor/Helpers/DDSPostprocessor.cs`：识别旧式未压缩 DDS；对 Unity 不支持的
   格式（16/24 位、RGBA 掩码等）自动转换为 `B8G8R8A8_UNORM`；`DDSProccesHelpers.cs`
   增加 `ConvertToBgra8`。
4. `scripts/linux/compare_terraingen.py`：`heightmap.txt` 改为数值容差 2e-5。
5. `MBModuleImportWizard.RunAutomatedImport` 增加可选 `includeDataConversion` 参数
   （默认 true，行为不变），支持无 `Module_system` 的真实模块仅执行资产阶段。
6. 新增 `Assets/MBEditor/Tools/Diagnostics/MBRealModRegression.cs`（环境变量驱动的真实
   模块/场景/compute 回归入口，不依赖游戏资源入库）与对应文档。

新增测试/fixture：

- `MBLinuxAssetPipelineTests`：+`DDSFormat_RecognizesLegacyUncompressedFormats`、
  `DDSPostprocessor_ProcessesUncompressedDdsWithoutFormatError`、
  `DDSPostprocessor_ConvertsLegacyL16ToRgba8`、`TexConv_UncompressedDdsToPng_ProducesRgbaPng`；
- `MBLinuxTerrainGeneratorTests`：+`CompareTerrainScript_UsesNumericToleranceForHeightmap`；
- `tests/linux/fixtures/dds/`：+`uncompressed_bgra8.dds`、`uncompressed_l16.dds` 与
  对应 Wine 基线；
- `smoke_tools.sh`：增加未压缩 BGRA8 修复/PNG、L16→BGRA8 转换、地形容差自检。

## 7. 验证命令与结果

- `bash scripts/linux/smoke_tools.sh`：PASS（SCO、ms_converter、texconv 新增未压缩用例、
  brf_sync、TerrainGenerator、地形容差自检）。
- `bash scripts/linux/verify.sh`：PASS（release checks 11 项、smoke、编译 0 error、
  EditMode **72/72**：既有 67 + 新增 5）。
- `bash scripts/linux/verify_gpu.sh`：PASS（20 项检查全绿：10 个内置 shader 编译 +
  `HatchlingErosion` 合成 Dispatch + `TintComposite` 合成 Dispatch，OpenGLCore / llvmpipe）。
- 真实回归重跑命令（示例，需本地合法游戏目录）：
  ```bash
  UMB_REAL_WARBAND_ROOT="<Warband>" UMB_REAL_WORK_DIR="<Logs/real-mod-regression/unity>" \
    UMB_REAL_MODULE=Native Unity -batchmode -nographics -projectPath . \
    -executeMethod MBRealModRegression.RunNativeImportBatch
  UMB_REAL_WARBAND_ROOT="<Warband>" UMB_REAL_WORK_DIR="<Logs/real-mod-regression/unity>" \
    Unity -batchmode -nographics -projectPath . \
    -executeMethod MBRealModRegression.RunSceneBatch
  UMB_REAL_WORK_DIR="<Logs/real-mod-regression/unity>" \
    xvfb-run -a -s "-screen 0 1280x1024x24" Unity -batchmode -force-glcore -projectPath . \
    -executeMethod MBRealModRegression.RunComputeBatch
  ```
- 日志/结果路径：
  - 无头验证：`Logs/linux-release.log`、`Logs/linux-smoke.log`、`Logs/linux-compile.log`、
    `Logs/linux-tests.log`、`TestResults/editmode.xml`
  - GPU：`Logs/gpu-verification.json`、`Logs/linux-gpu.log`
  - 真实回归：`Logs/real-mod-regression/unity/{native-import,scene-pipeline,compute,terrain_drift,module_structure,dds_audit}.json`
    与对应 `*.log`；探针汇总 `terrain_probe_summary.json`、`dds_uncompressed_matrix_summary.json`
    （均位于 `Logs/real-mod-regression/unity/`；游戏衍生的解包/高度图/纹理副本已清理）

## 8. 未覆盖项、已知差异与桌面补验路径

1. **真实 `Module_system` 缺失**：Native 只有编译后的 `.txt`，无法执行
   `ConfigurePaths → ConvertToJson → ScriptableObjects → Prefab`；NW/VC 仅为 WSE2 着色器目录，
   无法作为模块导入。真实 `.py` 为 0，`ms_converter` 真实数据转换与 Python 2 语法问题仍只在
   合成 20/20 样本上验证。需要用户提供合法 `Module_system` 后再补跑向导 Phase 2。
2. **桌面交互与真实地形视觉预览**：Unity 窗口点击/对话框/文件夹选择器、重启持久化、
   真实场景在桌面 GPU 下的 Erosion/Tint 预览与截图仍未完成（用户验收记录第 6 步 PARTIAL）；
   已更新 `docs/linux/desktop-gui-acceptance.md` 的补验清单。
3. **Windows 真机回归未做**：本次用 Wine 原 exe 做开发期基线，未在 Windows Unity 真机验证；
   已更新 `docs/linux/windows-regression-checklist.md`。L16 天空盒转换后与 Wine 基线存在
   ≤1 个 8-bit LSB 的舍入差异（尺寸/格式/mip/头一致）。
4. **非方形高度图 compute API**：`TerrainErosionProcessor.ProcessHeightmap` 仅支持方形数组，
   真实非方形场景未做 compute（生产 Unity Terrain 路径为方形）。
5. **许可证/授权决策仍为用户事项**（未替用户决定）：`TerrainGenerator` 上游无 LICENSE、
   `brf_sync` GPL-2.0 与 vcglib GPL-3.0 兼容性、`ms_converter` 恢复代码授权；详见
   `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md`。

## 9. 桌面补验路径（简明）

1. 启动桌面 Unity（非 `-nographics`），打开工程，执行
   `MBToolset → Diagnostics → Run GPU / Shader Verification`，确认全绿并保存
   `Logs/gpu-verification.json`。
2. 按更新后的 `docs/linux/desktop-gui-acceptance.md`：对真实 Warband 目录执行 Native
   导入（无 `Module_system` 时只能到资产阶段；Phase 2 需另提供合法 Module_system），
   并在真实场景的 Erosion/Tint tab 触发一次预览与截图。
3. 按 `docs/linux/windows-regression-checklist.md` 在 Windows 真机复核 6 个原 `.exe` 与真实
   模块导入/场景链路；把结果补充到发布验收记录（不要修改既有用户验收记录文件）。
