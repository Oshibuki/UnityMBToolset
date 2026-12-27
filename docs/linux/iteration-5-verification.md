# Iteration 5 验证记录（UMB-L15 / UMB-L20–L24）

> 环境：Deepin 25（Linux x86_64），Unity 6000.6.12f1（revision `ab2f669eaf9f`），
> 无头验证使用 `-batchmode -nographics`；GPU 验证使用 Xvfb + Mesa llvmpipe（OpenGL Core）。
> 全部 fixture 为合成最小样本，不含受版权保护的游戏资源。

## 1. 端到端模块导入（UMB-L15）

### 实现与测试入口

- 合成样本：`tests/linux/fixtures/module_e2e/module.ini` + 复用既有合成
  `Module_system/`（44 个 `.py`）、`brf/baseline/imported/synthetic.brf`、
  `dds/inputs/convert_bc1.dds` / `normal_bc3.dds`、`scn_synthetic.sco`、
  `terraingen/flora_db.json`。测试在临时目录中组装出最小 Warband 模块布局
  （路径含空格与中文），不写入任何游戏资产。
- 自动化入口：`MBModuleImportWizard.RunAutomatedImport(MBModule, ...)`
  （`Assets/MBEditor/Module/ModuleData/Utils/MBModuleImportWizard.cs`）按向导依赖顺序执行
  与 GUI 相同的步骤方法，无对话框；`MBScritableObjectDataCreator.ImportAllFiles(bool showDialogs)`
  可在无头模式跳过完成弹窗。
- EditMode 测试：`Assets/MBEditor/Tests/EditMode/MBLinuxEndToEndTests.cs`
  `SyntheticModule_EndToEndImport_WizardToSceneTerrainAndExport`。
- 修复：`ImportTexturesForBrf` 之前用完整文件名 `tex_diffuse.dds` 匹配 BRF data.json 中不带
  扩展名的纹理名 `tex_diffuse`，Linux/Windows 均会漏拷贝纹理；现同时注册文件名与去扩展名键，
  并移除误用 `Debug.LogError` 打印纹理路径的问题。

### 实测链路（Linux，全部通过）

| 阶段 | 实际执行 | 结果 |
|---|---|---|
| BRF 导入 | `BRFSyncHandler.ExportBRF` → `ExternalTools/linux/brf_sync`；生成 data.json、网格/骨骼/动画/碰撞文件与 `MBBrfData` 资产 | 1/1 成功，日志无 `.exe not found` / `not found at` |
| 纹理导入与修复 | `ImportTextures` 复制 2 个 DDS 到 BRF `Textures/`，`DDSPostprocessor.Procces` → 原生 `texconv` 修复 mipmap（8×8 1 mip → 4 mips） | 2 个 DDS 到位，mipmap=4 |
| 材质 | `CreateMaterials` 生成 `Materials/mat_synthetic.mat`，加载 shader 与 `_MainTex` 引用 | 材质可加载，纹理引用非空 |
| BRF 数据与数据库 | `PopulateBrfData` → `CreateBRFDataBase`（1 个 BRF、1 个 model group）→ `AssignMaterials` 建立 UnityMaterial 引用 | BRFDataBase 可加载，材质已链接 |
| JSON 转换 | `ConvertToJson` 经向导逐 converter 调用原生 `ms_converter`（20 个 converter） | 20/20 `*_full.json`，`itm_dummy` 等数据正确 |
| ScriptableObject | `CreateScriptableObjects` 生成 12 类数据资产（items/factions/troops/scenes/...） | `itm_dummy.asset`、`kingdom_1.asset` 等可加载，模块引用非空 |
| 模型/实体 Prefab | `CreateModels` 生成 1 个 model prefab；`CreatePrefabs` 生成实体 prefab（2 items、2 scene props、2 flora、1 粒子） | `ResourcesHasModels=true`，Prefabs 目录存在文件 |
| 保存/重载 | `AssetDatabase.SaveAssets` + `Refresh` 后从磁盘重新加载 MBModule 与关键资产 | 资产文件存在且可加载，模块列表非空 |
| 场景/地形 | `ScoHelpers.ExtractSco`（原生 `mab_sco_unpack`）→ `MBTerrainGeneratorHelpers.ExtractHashData`（原生 `TerrainGenerator`，41×41 高度图 + flora.json）→ `MBSceneDataManager.RepackSCO`（原生 `mab_sco_repack`）→ `ExportProps` | Repack 与 `sco_baseline/scn_synthetic_repacked.sco` **逐字节一致**；导出 props JSON 含 entry/item，共 2 条 |

日志中未出现 `.exe not found`、`not found at`、`tool not found`、`tool is not executable` 类错误
（测试内对 LogError/Exception 做了过滤断言）。

### GUI 受限步骤（未在无头环境覆盖，留待桌面手工验收）

无头测试直接调用向导步骤方法，**未覆盖**：
- Unity 编辑器窗口绘制、按钮/文本输入/文件夹选择器、确认对话框；
- 关闭并重新打开 Unity 编辑器后的真实重启加载（测试仅做到 SaveAssets + Refresh + LoadAssetAtPath）；
- 桌面图形设备下的场景/地形视觉渲染；
- 真实 Warband 模块（含 Native）的完整 GUI 向导。

手工验收路径与逐步清单见 `docs/linux/desktop-gui-acceptance.md`；可用
`bash scripts/linux/prepare-synthetic-module.sh /tmp/umb-synthetic-warband` 生成纯合成 Warband
目录（含合成 `Native` 与 `SyntheticLinuxModule`）后在 Unity 桌面中按清单执行。

## 2. 发布质量（UMB-L20–L24）

### UMB-L20 Windows 死资产清理 — 完成

- 删除（含 `.meta`）：`Assets/MBEditor/ExternalTools/mb_data_to_json.exe`、
  `MabScoTools/mab_sco_unpacked_reindex.exe`、`MabScoTools/mab_sco_unpacked_raise_height.exe`、
  `MabScoTools/mab_sco_mo_remap_all_with_log.ps1`；
  删除死代码 `Assets/MBEditor/Tools/BRFProcces/BRFProcessHandler.cs`（无调用方）。
- **更正（真实 Mod 回归发现）**：`MabScoTools/python38.dll` 不是死资产——它是 Windows
  `mab_sco_unpack.exe`/`mab_sco_repack.exe`（PyInstaller 打包）的运行时依赖；缺失时 Wine 原
  exe 直接以退出码 53 无输出退出。已恢复该 DLL 与 `.meta`，并在
  `scripts/linux/check_release.py` 增加保留检查。详见 `docs/linux/real-mod-regression.md`。
- 移除 `MBTool.MBDataJsonConverter` 枚举/路径解析/显示名与
  `MBPathHelpers.MBDataJsonConverterPath()`；`MBToolResolverTests` 同步更新。
- 保留 6 个在用 Windows `.exe` 与原有 Windows 路径解析不变（Windows 行为不变）：
  `texconv.exe`、`Converters/ms_converter.exe`、`MabScoTools/mab_sco_unpack.exe`、
  `MabScoTools/mab_sco_repack.exe`、`TerrainGenerator/TerrainGenerator.exe`、`BrfSync/brf_sync.exe`。
- 业务 C# 不再直引 `.exe`：把桌面文件管理器启动逻辑抽到
  `Assets/MBEditor/Helpers/MBPlatformIntegration.cs`（平台适配层，含 `explorer.exe`/`open`/`xdg-open`）；
  `scripts/linux/check_release.py` 扫描 `Assets/MBEditor`（排除 Tests 与平台适配文件
  `MBToolResolver.cs`、`MBPlatformIntegration.cs`、`MBEditorSettings.cs`、`MBEditorSettingsWindow.cs`）
  确认无业务代码直引 `.exe`。

### UMB-L21 Linux 文档与安装脚本 — 完成（文档可从干净归档复现）

- 新增 `scripts/linux/setup-tools.sh`（`--check` 只检查）：设置可执行位、检查
  `python3 >= 3.8`、核心命令、`ldd` 共享库、20 个 converter 脚本、只读探针
  （`brf_sync --version`、`ms_converter --list --json`、`texconv --help`）与 Unity 版本提示。
- 新增 `scripts/linux/prepare-synthetic-module.sh`：生成纯合成 Warband 目录供桌面 GUI 手工验收。
- 更新 `README.md`（Linux 支持状态、Unity 6000.6.12f1、快速开始、`mb_warband_linux`/Proton 说明、
  文档链接）与 `RepoDoc/InstallationGuide.md`（Linux 原生安装、依赖、setup/verify 步骤、路径配置、
  已知限制与故障排查、Windows 步骤保留）。
- 新增 `docs/linux/desktop-gui-acceptance.md`、`gpu-shader-verification.md`、
  `windows-regression-checklist.md`、`ci.md` 与本记录；更新 `tests/linux/fixtures/README.md`。
- 干净环境复现：从本提交的 `git archive` 解包到临时目录（无 `Library/`、无本机日志缓存）后执行
  `bash scripts/linux/setup-tools.sh` 与 `bash scripts/linux/smoke_tools.sh`，结果见第 4 节。

### UMB-L22 CI 配置 — 完成（本地可验证；远端 Actions 未运行）

- 新增 `.github/workflows/linux-verify.yml`：
  - `linux-static`（`ubuntu-latest`）：`setup-tools.sh` + `check_release.py` + `smoke_tools.sh`；
  - `linux-unity`（自托管 `[self-hosted, linux, unity-6000.6.12f1]`）：`setup-tools.sh --check` +
    `verify.sh`（发布检查 + smoke + 编译 + EditMode 测试），`if: always()` 上传
    `Logs/` 与 `TestResults/`（artifact `linux-verify-logs`）；
  - `linux-gpu`（可选，`workflow_dispatch` 且 `run_gpu=true`）：`verify_gpu.sh`，上传
    `Logs/gpu-verification.json` 与 `Logs/linux-gpu.log`；
  - 触发：push `main`、PR、`workflow_dispatch`。
- 主分支绿灯标准、自托管 runner 准备、日志/XML 下载路径见 `docs/linux/ci.md`；
  Windows 回归使用 `docs/linux/windows-regression-checklist.md` 手动 checklist。
- 本地流水线 `scripts/linux/verify.sh` 已纳入发布检查（`check_release.py` + `setup-tools.sh --check`）
  且实测通过；未 push、未创建 PR，因此 GitHub Actions 远端执行未验证（仅做 YAML 解析检查）。

### UMB-L23 GPU/着色器验证 — 软件 GL 下完成；物理 GPU/Windows 截图对照留待桌面

- 新增 `Assets/MBEditor/Helpers/MBGpuSupport.cs`、`Assets/MBEditor/Tools/Diagnostics/MBGraphicsVerification.cs`、
  `scripts/linux/verify_gpu.sh`（Xvfb + Mesa llvmpipe OpenGL Core，非 `-nographics`）。
- 实测（`Logs/gpu-verification.json`、`Logs/linux-gpu.log`）：OpenGLCore / llvmpipe 下
  10 个内置管线 shader 全部编译无错；`HatchlingErosion`（`CSErosion`）32×32 合成高度图 Dispatch
  通过（`maxDelta=0.112055`）；`TintComposite`（`CompositeAll`/`CompositeRegion`）8×8 Dispatch
  通过（读回 `(0.502,0.251,0.749)` vs 期望 `(0.500,0.250,0.750)`，`maxDiff=0.0020`）。
- 修复真实跨平台 shader 问题：`TintComposite.compute` 的 `sampler_Layer0` 在 OpenGL Core 下
  不被识别（kernel 无效、输出全黑），已改用内联采样器 `linear_clamp_sampler`。
- 降级提示：无 Compute/Null 设备时 `TerrainErosionProcessor` 记录含原因的警告并原样返回高度图，
  `ErosionTab`/`TintTab` 显示 HelpBox，`TintTab` 禁用 GPU 合成但保留图层编辑/PPM bake；
  `MBLinuxRobustnessTests.ComputeShaders_WithoutGpu_DegradeGracefullyWithHint` 覆盖。
- 未覆盖：物理 GPU 驱动、Vulkan 专项、与 Windows 关键场景截图对照（无 Windows/GPU 桌面）；
  桌面验收步骤与未覆盖清单见 `docs/linux/gpu-shader-verification.md`。

### UMB-L24 工具错误诊断与批处理稳定性 — 完成

- `MBProcessRunner`：新增 `Cancelled` 状态与可选 `CancellationToken`（`Run`/`RunPath`），
  轮询等待（100ms 切片）以便取消/超时，杀进程后等待回收避免僵尸；失败 `ErrorMessage` 包含
  退出码、完整命令行、`STDERR:` 摘要（截断 2000 字符）与 `STDOUT:` 摘要；取消/超时消息含命令与 stderr。
- `BRFSyncHandler.ExportAllBRFs` 支持取消（循环前/每个文件前检查，导出过程透传 token）；
  `MBSCOHelpers.Unpack` 失败时记录包含路径/错误的 `LogError`；`BrfSyncExecutor` 超时日志附带
  `ErrorMessage`；其余工具调用点均已记录 `result.ErrorMessage`（工具名/命令/退出码/stderr 摘要）。
- 新增测试 `MBLinuxRobustnessTests` 与 `MBProcessRunnerTests` 扩展：
  - 取消 `/bin/sleep` 无僵尸、取消标志与诊断信息；
  - 超长路径（>260 字符）+ 中文 + 空格脚本执行、只读 SCO 解包、只读 DDS 经 texconv 修复（逐字节
    对齐基线）、ms_converter 在中文/空格路径转换；
  - 工具失败诊断包含工具名/命令/退出码/stderr 摘要；`Unpack` 失败写入 Console 错误日志；
  - `ExportAllBRFs` 预取消返回 0 且不产生输出目录，正常导出 2/2；
  - 无 GPU 时 Compute Shader 降级提示与输入不变；
  - 10 个 shader 与 2 个 compute shader 资产可加载。
- 只读 DDS 修复：`DDSProccesHelpers` 在调用 texconv 前对输入/目标文件做只读属性清理
  （`MBFileSystemUtil.ClearReadOnlyAttribute`），避免 Linux 只读文件导致原地修复静默失败。

## 3. 编译与测试结果

执行 `bash scripts/linux/verify.sh`（见本节末尾日志路径）：

- 发布检查：`setup-tools.sh --check` 与 `check_release.py` PASS；
- 工具 smoke：PASS（SCO / ms_converter / texconv / brf_sync / TerrainGenerator，全部合成样本，
  无 Wine）；
- Unity 6000.6.12f1 批处理编译：exit 0，`Logs/linux-compile.log` 无 `error CS`；
- EditMode：`TestResults/editmode.xml` `testcasecount="72" passed="72" failed="0"`
  （既有 57 个 + 迭代 5 的 10 个 + 真实 Mod 回归补充的 5 个测试：未压缩 DDS 格式识别/处理/
  PNG/L16→BGRA8 转换与地形容差脚本测试）。

日志路径：
- `Logs/linux-release.log`
- `Logs/linux-smoke.log`
- `Logs/linux-compile.log`
- `Logs/linux-tests.log`
- `TestResults/editmode.xml`
- GPU：`Logs/linux-gpu.log`、`Logs/gpu-verification.json`

## 4. 干净环境复现记录

对本次迭代提交执行 `git archive HEAD | tar -x -C /tmp/umb-clean-XXXXXX`（临时目录无
`Library/`、无 `Logs/`、无预先配置环境），并故意 `chmod -x` 去掉 `texconv` 可执行位以模拟
权限丢失：

- `bash scripts/linux/setup-tools.sh`：自动恢复 `texconv` 的 `+x`，Python 3.12.13、核心命令、
  `ldd` 共享库、20 个 converter 脚本、`brf_sync --version`、`ms_converter --list --json`、
  `texconv --help` 检查全部 OK，输出 `PASS: Linux native tools ready`；
- `bash scripts/linux/setup-tools.sh --check`：仅检查模式 PASS；
- `bash scripts/linux/smoke_tools.sh`：`PASS: SCO, ms_converter, texconv (DDS), brf_sync,
  TerrainGenerator native smoke + Windows baseline match`；
- `python3 scripts/linux/check_release.py`：`PASS: 11 checks passed`（含 `python38.dll` 保留检查）。

（干净归档未重新运行完整 Unity 编译/EditMode，因为 Unity `Library/` 导入需数分钟且与当前
工作树共享同一已安装许可证；完整 `verify.sh` 结果见第 3 节。）

## 5. 剩余风险与待用户事项

1. **许可证/授权决策（用户决策项，未替用户决定）**：
   - `TerrainGenerator` 上游 `Swyter/warband-terraingen` 无 LICENSE 文件，CLI/导出器/flora
     扩展按原 exe 行为与反汇编重写；正式再分发前需确认授权与复刻风险。
   - `brf_sync` 为 GPL-2.0，内置 vcglib 为 GPLv3 文本，存在上游 GPL 兼容性问题；需法务/用户确认。
   - `ms_converter` 源码由仓库内 `ms_converter.exe` 恢复并移植到 Python 3，上游未附独立许可证；
     以原仓库条款为准。
   - 详见 `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md`。
2. **桌面 GUI 与外观验收未做**：无头测试覆盖向导数据链路；Unity 桌面窗口交互、重启真实加载、
   真实 Warband 模块（含 Native）和场景编辑器各 tab 需按 `docs/linux/desktop-gui-acceptance.md`
   手工验收。
3. **GPU/Shader 验证边界**：本次在 Xvfb + Mesa llvmpipe（软件 OpenGL Core）上验证通过；物理 GPU
   驱动、Vulkan 以及 Windows 关键场景截图对照未执行，路径见 `docs/linux/gpu-shader-verification.md`。
4. **Windows 真机回归未做**：Windows 路径/资产已保持，但真机编译、向导与工具调用需按
   `docs/linux/windows-regression-checklist.md` 在 Windows 执行。已知 Windows WIC Fant 采样与
   Wine 基线（Linux texconv 复刻最近邻）在 DDS 重采样像素上可能不同（尺寸/格式/mip 布局不变）。
5. **CI 远端未验证**：workflow 仅本地语法检查；自托管 Unity runner 的许可证激活、标签与存储需
   用户/运维配置后首次运行确认。
6. **真实资源回归已完成可自动化部分**：已用本地 Steam Warband `Native` 完成真实 BRF/纹理/
   场景/terrain hash/Erosion+Tint compute 回归，并修复未压缩 DDS 导入（新增 BGRA8 转换）与
   `python38.dll` 保留问题；真实 Native 缺少 `Module_system`（NW/VC 仅为 WSE2 着色器目录，无
   真实 `.py`），向导 Phase 2 与桌面交互/真实地形预览仍需补验。完整报告：
   `docs/linux/real-mod-regression.md`。
