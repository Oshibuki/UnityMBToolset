# UnityMBToolset Linux 兼容性评估与迭代计划

> 文档版本：v0.1（2026-12-26）  
> 适用范围：UnityMBToolset v0.2.6-beta（本地 `main` @ `3280de8`）  
> 上游仓库：https://github.com/Oshibuki/UnityMBToolset  
> 本仓库远端：`origin`（已有，未改动），`upstream`（本轮新增，指向同一上游地址）  
> 本轮性质：调研 + 计划 + 配置 `upstream`；**未修改任何产品代码**

---

## 1. 执行摘要

UnityMBToolset 是面向 **Unity 6000.4.0f1** 的 **Editor-only** 工具集，用于在 Unity 中导入/编辑/导回 Mount & Blade: Warband 的模块数据、BRF 资源、SCO 场景和地形。项目主体是 C# Unity Editor 代码与 HLSL/Compute Shader，约 **226 个 C# 文件、88,636 行**（`find Assets -name '*.cs'` 统计），另有 14 个 shader/compute 文件。

**核心判断：主体 C#/Unity 代码没有 Win32、注册表、COM、DllImport 或 WinForms 依赖，跨平台障碍集中在"外置 Windows 可执行工具 + 少量平台/路径假设"，属于可控移植而非重写项目。**

主要障碍：

1. **5 组在用的 Windows PE 外置工具被硬编码调用**：`texconv.exe`、`brf_sync.exe`、`ms_converter.exe`、`mab_sco_unpack.exe`/`mab_sco_repack.exe`、`TerrainGenerator.exe`（另有未使用的 `mb_data_to_json.exe`、`mab_sco_unpacked_reindex/raise_height.exe`、`python38.dll` 和 PowerShell 脚本）。它们在 `Assets/MBEditor/Helpers/MBPathHelpers.cs:27-59` 中被固定为 `.exe` 路径；且**这些外置工具的源码不在本仓库中**（仅有二进制和文档），是最大的交付风险。
2. **游戏目录验证写死 `mb_warband.exe`**：`Assets/MBEditor/Core/Settings/MBEditorSettings.cs:38` 会拒绝原生 Linux 版 Warband（Steam 启动项中 Linux 可执行文件为 `mb_warband_linux`）。Proton/Wine 目录因仍含 `.exe` 可以通过。
3. **Linux 大小写敏感、路径归一化、文件属性与桌面集成差异**：多处按精确大小写查找外部目录/文件；`FileAttributes`/只读属性处理、`cmd.exe` 兜底复制、`xdg-open`/RevealInFinder 需逐项加固。
4. **工程完全没有测试与 CI 基线**：无测试目录、无 CI 配置；本机也没有可用的 Unity 6000.4 Linux 编辑器（仅有一个空的 `~/Unity/Hub/Editor/2022.3.62f3c1` 目录，无二进制/许可证）。因此"Linux 上可构建、可验证"需要先作为迭代 1 的能力补齐。

**建议的第一个迭代（Iteration 1）**：先交付一个不依赖任何 Windows `.exe` 的 **Linux 最小可验证闭环**——Unity 6000.4 Linux 工程可打开/编译/跑 EditMode 测试；新增平台与工具路径解析器、统一进程执行器；设置页接受 Linux Warband 目录；纯 C# 用 fixture 完成一次 JSON→ScriptableObject 导入与地形 hash roundtrip；提供"Linux 预检"诊断入口列出每个外置工具的解析状态。之后每个迭代替换一组外置工具，逐步打通模块导入、BRF 同步、场景导入/导出全链路。

---

## 2. 调研范围与仓库现状

### 2.1 Git 状态（调研前）

- 当前分支：`main`，跟踪 `origin/main`，工作区干净，无未提交改动。
- 已有远端：`origin` → `https://github.com/Oshibuki/UnityMBToolset.git`。
- 本轮仅新增远端：`upstream` → `https://github.com/Oshibuki/UnityMBToolset`（保留 `origin` 与本地所有内容不变）。

### 2.2 本机环境（Linux 主机）

| 项目 | 现状 | 影响 |
|---|---|---|
| 系统 | Deepin 25（Linux x86_64），Bash 5.2 | 符合目标平台 |
| Unity Editor | 未安装可用版本；`~/Unity/Hub/Editor/2022.3.62f3c1` 为空目录；无 Unity 许可证文件 | **迭代 1 的前置阻塞**：需安装 Unity 6000.4.0f1 Linux Editor 并激活许可证 |
| 工具链 | `python3` 3.12.13、`cmake`、`gcc/g++/clang`、`xvfb-run` 可用 | 可用于构建 Linux 版 C++/Python 外置工具 |
| Wine | `/home/chjlxxc/Applications/bin/wine` 存在 | 仅可作为过渡兼容方案，不应作为 Linux 支持的最终依赖 |
| 网络 | 可访问 GitHub/公开网络 | 可拉取 Unity 包与外置工具上游源码 |

> 本轮没有实际启动 Unity 编译或运行测试；所有"可直接/需适配"判断基于静态代码与二进制格式检查。

---

## 3. 技术栈、构建与打包方式

### 3.1 技术栈

- **引擎/编辑器**：Unity `6000.4.0f1`（`ProjectSettings/ProjectVersion.txt:1-2`，revision `8cf496087c8f`）。
- **语言**：C#（Unity Editor 脚本，226 文件/约 8.86 万行）；HLSL/CG surface shader 与 Compute Shader（14 个文件在 `Assets/MBEditor/Shaders` 与 SceneDataManagerTabSystem 下）。
- **程序集**：`Assets/MBEditor/MBToolset.asmdef`（`rootNamespace: MBToolset`，引用 `Unity.Mathematics`、`Unity.Burst`、`Unity.ProBuilder`、`Unity.AI.Navigation` 等）。`allowUnsafeCode: false`，无原生插件。
- **渲染管线**：内置管线（`ProjectSettings/GraphicsSettings.asset:39` `m_CustomRenderPipeline: {fileID: 0}`），线性色彩空间（`ProjectSettings/ProjectSettings.asset:50`）。
- **关键包**（`Packages/manifest.json`）：ProBuilder 6.0.9、AI Navigation 2.0.11、Mathematics 1.3.3、Newtonsoft Json 3.2.2、Terrain Tools 5.3.2、Shader Graph 17.4.0、Input System 1.19.0、Test Framework 1.6.0（经 `com.unity.feature.development` 引入，`Packages/packages-lock.json:61-72`）；另有 git 依赖 `com.chaser324.unity-wireframe`（`Packages/manifest.json:3`）。
- **C# 侧平台相关调用**：无 `DllImport`、无 `Microsoft.Win32`/Registry、无 `System.Drawing`/WinForms、无 `System.Management`；平台条件编译只有 `MBSCOHelpers.cs:522-528` 的 `UNITY_EDITOR_WIN/OSX/LINUX`（已实现 `xdg-open` 分支）和通用的 `UNITY_EDITOR` 守卫。

### 3.2 外置工具（`Assets/MBEditor/ExternalTools/`）

通过 `file` 与 `strings` 检查：

| 文件 | 格式/技术 | 当前用途（C# 调用点） | 源码是否在仓库 |
|---|---|---|---|
| `texconv.exe` (952 KB) | PE32+ x64，MSVC 运行库（DirectXTex 工具） | `DDSProccesHelpers.cs:9-35,37-89`；`TerrainPalleteHelpers.cs:327-413`；被 `DDSPostprocessor.cs:54,64` 调用，进而被 `MBModuleImportWizard.cs:878`、`BrfSyncExecutor.cs:490` 调用 | 否（上游 DirectXTex 开源） |
| `brf_sync.exe` (346 KB) | PE32+ x64 C++（OpenBRF 衍生，Qt-free），需 MSVC 运行库 | `BRFSyncHandler.cs:33,117-216`（`info/export/import`）；见 `BRF_SYNC.md` | 否（文档提到 CMake 工程与 OpenBRF 源码，但未跟踪） |
| `ms_converter.exe` (4.1 MB) | PE32+ x64，PyInstaller 打包 Python 2.7（`python27.dll`） | `MBModuleImportWizard.cs:1360-1446`；`BrfSyncExecutor.cs:186-229`；`cli_api.md` 说明 20 个 converter | 否（20 个 converter 脚本不在仓库） |
| `mab_sco_unpack.exe` / `mab_sco_repack.exe`（各约 3.7 MB，32 位） | PE32 x86，打包 Python 3.8 + 旁置 `python38.dll` | `ScoHelpers.cs:33-34`；`MBSCOHelpers.cs:166-360`；`MBSceneDataManager.cs:635-697`；`ExportTab.cs:738-741` | 否（Swyter/mab-tools 开源，可取其 Python 源码） |
| `TerrainGenerator.exe` (388 KB) | PE32+ x64 C++，只依赖 KERNEL32 | `MBTerrainGeneratorHelpers.cs:25-49`；`MBTerrainRegenerator.cs:346-348`；`MBRegenerationHelper.cs:532-534` | 否（cmpxchg8b/Swyter 恢复的源码，需另行获取） |
| `mb_data_to_json.exe` (4.0 MB) | PE32，py2exe Python 2.7（`python27.dll`，内含 `.pyo`） | **无调用方**：仅 `MBPathHelpers.cs:32-35` 定义路径方法且无人使用 | 否 |
| `mab_sco_unpacked_reindex.exe`、`mab_sco_unpacked_raise_height.exe` | PE32 x86 | **无 C# 调用** | 否 |
| `python38.dll` | PE32 DLL（Windows） | 上述 mab_sco exe 的运行时（迭代 5 真实 Mod 回归确认必须保留；缺失时原 exe 退出码 53，已恢复） | 否 |
| `mab_sco_mo_remap_all_with_log.ps1` | PowerShell | 未使用；且引用的 `.cmd` 不在仓库中 | 否 |

### 3.3 构建与打包

- 仓库是纯 Unity 工程：**没有** `.csproj`/`.sln`、没有构建脚本、没有 CI（`.github/` 不存在）、没有测试目录。
- 唯一"构建"方式是 Unity Editor 打开工程并编译 `MBToolset` 程序集；项目为 Editor-only 设计（`README.md:54-59`）。
- 外置工具二进制随 Unity 资产一起提交，由 Unity `DefaultImporter` 导入（如 `brf_sync.exe.meta`）；C# 通过绝对路径直接启动它们。

---

## 4. 兼容性评估

### 4.1 Windows 依赖点清单

> 行号均为当前 `main` 源码中的实际位置。类型说明：A=可执行文件/进程，B=路径/文件系统，C=OS/桌面集成，D=图形/运行环境，E=文档/资产。

| ID | 依赖点 | 文件位置（证据） | 类型 | 对 Linux 的影响 | 处置方向 |
|---|---|---|---|---|---|
| W1 | 外置工具路径写死为 `*.exe`（含未使用的 `mb_data_to_json.exe`） | `Assets/MBEditor/Helpers/MBPathHelpers.cs:27-59`（`texconv.exe`、`mb_data_to_json.exe`、`mab_sco_unpack.exe`、`mab_sco_repack.exe`、`TerrainGenerator.exe`、`brf_sync.exe`） | A | Linux 无法执行 PE；所有调用前 `File.Exists` 失败，对应功能直接不可用 | 平台化工具解析器（按 OS 返回工具路径）；保持 Windows 返回不变 |
| W2 | `texconv.exe` 调用（DDS 尺寸/mipmap 修复、DDS→PNG 法线） | `Assets/MBEditor/Helpers/DDSProccesHelpers.cs:9-35,37-89`；`Assets/MBEditor/Helpers/TerrainPalleteHelpers.cs:327-413`；触发点 `Assets/MBEditor/Helpers/DDSPostprocessor.cs:52-65`、`Assets/MBEditor/Module/ModuleData/Utils/MBModuleImportWizard.cs:878`、`Assets/MBEditor/Tools/BRFProcces/BrfSyncExecutor.cs:490` | A | 模块导入/BRF 同步遇到坏尺寸或错误 mipmap 的 DDS 时无法修复；地形 palette 法线转换失败 | 使用 DirectXTex Linux 构建的 `texconv`，或用 C# 实现等价 DDS 尺寸/mipmap 修复与解码转换 |
| W3 | `brf_sync.exe` 调用（`info/export/import`） | `Assets/MBEditor/Tools/BRFProcces/BRFSyncHandler.cs:33,117-216`；文档 `Assets/MBEditor/ExternalTools/BrfSync/BRF_SYNC.md:43,77,100,238,258-267` | A | BRF 扫描、同步、导入导出全部失败；这是模块资源导入的核心入口 | 取得 OpenBRF 衍生源码在 Linux 下用 CMake 构建，或在 C#/Python 重写解析器；先用样本做输出对照 |
| W4 | `ms_converter.exe` 调用（Module System Python → JSON） | `Assets/MBEditor/Module/ModuleData/Utils/MBModuleImportWizard.cs:1360-1446`；`Assets/MBEditor/Tools/BRFProcces/BrfSyncExecutor.cs:186-229`；文档 `Assets/MBEditor/ExternalTools/Converters/docs/cli_api.md:3-5,199-217` | A | 20 类模块数据（troops/items/scenes/...）无法从 `.py` 转成 JSON，模块导入流程卡死 | 用 Python 3 重写/移植 20 个 converter 并以脚本方式调用（或提供 Linux 可执行）；输出必须与 Windows 基线一致 |
| W5 | `mab_sco_*.exe` 调用（SCO 解包/重打包） | `Assets/MBEditor/Tools/SceneEditor/ScoHelpers.cs:33-34`；`Assets/MBEditor/Tools/SceneEditor/Splatmap/MBSCOHelpers.cs:166-360`；`Assets/MBEditor/Tools/SceneEditor/SceneManager/MBSceneDataManager.cs:635-697`；`Assets/MBEditor/Tools/SceneEditor/SceneManager/SceneDataManagerTabSystem/ExportTab.cs:738-741` | A | 场景导入时 SCO 解包失败、场景导出时无法 repack，场景编辑链路不可用 | 取 Swyter/mab-tools 的 Python 源码打包为 Linux 原生脚本/可执行，去掉 `python38.dll` |
| W6 | `TerrainGenerator.exe` 调用 | `Assets/MBEditor/Tools/SceneEditor/MBTerrainGeneratorHelpers.cs:25-49`；`Assets/MBEditor/Tools/MBTerrainRegenerator.cs:346-348`；`Assets/MBEditor/Tools/MBRegenerationHelper.cs:532-534`；调用链 `Assets/MBEditor/Tools/SceneEditor/MBSceneImporter.cs:768`、`Assets/MBEditor/Tools/SceneEditor/SceneManager/MBSceneDataManager.cs:955`、`Assets/MBEditor/Tools/MBRegenerationHelper.cs:904` | A | 场景导入/地形重建无法生成 `heightmap.txt`/`mesh.txt`/`normals.txt` 等基础数据 | 获取源码 Linux 构建，或用 C# 按文档算法重写并用基线对照 |
| W7 | 游戏目录验证要求 `mb_warband.exe` | `Assets/MBEditor/Core/Settings/MBEditorSettings.cs:33-43`（第 38 行） | B/C | 原生 Linux Warband 安装目录没有 `.exe`（Steam Linux 启动项为 `mb_warband_linux`），设置页始终提示无效、阻断后续 UI；Proton/Wine 目录可通过 | 接受 `mb_warband_linux` 与 `mb_warband.exe`，或改为以 `Modules`+`Textures` 为主要判据 |
| W8 | `cmd.exe /c copy /Y` 兜底文件复制 | `Assets/MBEditor/Tools/SceneEditor/Splatmap/MBSCOHelpers.cs:450-486`（第 463 行） | A/C | `ForceCopyFile` 在普通复制失败后尝试启动 `cmd.exe`，Linux 必然抛异常并失败 | 改为纯托管复制/重试，或使用平台抽象；移除 `cmd.exe` |
| W9 | 进程调用形态不统一（多处重复 `ProcessStartInfo`，字符串拼参数） | `BRFSyncHandler.cs:171-179`；`DDSProccesHelpers.cs:20-29,64-73`；`TerrainPalleteHelpers.cs:364-372`；`MBTerrainGeneratorHelpers.cs:59-70`；`MBSCOHelpers.cs:181-190,321-330`；`ScoHelpers.cs:52-63`；`MBModuleImportWizard.cs:1392-1400`；`BrfSyncExecutor.cs:202-210`；死代码 `BRFProcessHandler.cs:30-46` | A | `CreateNoWindow` 在 Linux 被忽略无害；但字符串拼引号、工作目录、超时/僵尸进程、stderr 读取在 Linux 下更易出错；脚本/二进制需要可执行权限 | 引入统一 `MBProcessRunner`，使用 `ArgumentList`、统一超时/错误/log；所有调用点迁移 |
| W10 | 大小写敏感假设（精确目录名/文件名） | `MBModuleImportWizard.cs:871`（`Directory.GetDirectories(..., "Textures", ...)`）；`MBModuleImportWizard.cs:1560`（精确 `RequiredModuleFile`）；`BRFSyncHandler.cs:89`（`*.brf`）；`DDSPostprocessor.cs:9`、`TerrainPalleteHelpers.cs:312`（`*.dds`）；`MBEditorSettings.cs:129`（`data.json`）；`MBModuleImporterWindow.cs:222`（`module.ini`）；`MBEditorUtility.cs:411` 等 | B | Windows 不区分大小写可容忍 `Textures/textures`、`.BRF/.brf`、`Module.ini` 等差异；Linux 会漏文件或直接判定缺失，且往往静默失败 | 对外部 M&B 数据目录做大小写不敏感解析；对扩展名枚举做兼容；fixture 测试 |
| W11 | Unity 资产路径归一化依赖字符串替换 | `MBPathHelpers.cs:13-23`（`Replace('\\','/')` 与 `FullToUnityPath`）；`RGLDecoratorBridge.cs:229`；`FloraSharedUtils.cs:158`；`TintTab.cs:1423-1424`；`FloraPresetManager.cs:341-342`；`MBScritableObjectDataCreator.cs:534`；`MBSplatmapImportHelper.cs:542-548` | B | 多数逻辑只处理 `\\`→`/`，Linux 原生用 `/` 通常可用；但混合分隔符、`Application.dataPath` 前后缀匹配、结尾斜杠差异会制造难以定位的路径错误 | 统一用 `ConvertToUnityPath`/`Path.GetRelativePath` 并补单测 |
| W12 | Unix 文件属性差异 | `TerrainPalleteHelpers.cs:350-361`（`File.SetAttributes(..., FileAttributes.Normal)` 后删除）；`MBSCOHelpers.cs:393-403`（`FileAttributes.ReadOnly` 读取/清除） | B | .NET on Linux 对 `File.SetAttributes` 支持有限，可能抛 `PlatformNotSupportedException`；`TerrainPalleteHelpers` 中该异常会被捕获并直接 `return`，导致 DDS→PNG 转换静默失败 | 加平台分支/异常降级；Linux 用 `chmod` 语义或直接删除可写文件；补测试 |
| W13 | 桌面集成调用 | `MBSCOHelpers.cs:517-529`（已含 `UNITY_EDITOR_LINUX` → `xdg-open`）；`MBSCOHelpers.cs:538`；`AiMeshExportTab.cs:147,331`（`EditorUtility.RevealInFinder`）；`MBEditorSettingsWindow.cs:59`（`OpenFolderPanel`）；`ExportTab.cs:715`（`SaveFilePanel`） | C | Linux 桌面环境可用；无桌面/无 `xdg-open` 环境会失败或抛异常；不影响无头逻辑测试 | 保留 `xdg-open` 分支，调用处加异常捕获与降级日志；纳入手工验收 |
| W14 | 图形/Compute Shader 环境差异 | `Assets/MBEditor/Tools/SceneEditor/SceneManager/SceneDataManagerTabSystem/ErosionTab.cs:447-451`、`TerrainErosionProccesor.cs:415-425`（`HatchlingErosion`）；`TintTab.cs:1525-1557`（`TintComposite`）；`Map2D.cs:19,76-80`（按 `graphicsUVStartsAtTop` 分支）；shader 为内置管线 `#include "UnityCG.cginc"` | D | Linux 下 Unity 使用 Vulkan/OpenGL，不再是 D3D11；Compute Shader 与 `RenderTexture` 拷贝路径、地形着色器可出现编译/结果差异；`-nographics` 无法覆盖 GPU 相关路径 | 配置带 GPU 的 Linux 验证环境；对 compute/shader 做冒烟与截图对比；无 GPU 的 CI 只跑纯逻辑测试 |
| W15 | Unity 版本/许可证前置条件 | `ProjectSettings/ProjectVersion.txt:1-2`（6000.4.0f1）；本机仅空目录 `~/Unity/Hub/Editor/2022.3.62f3c1`、无许可证 | D/E | 没有 6000.4 Linux Editor + 许可证就无法编译/跑测试，任何"Linux 可运行"都无法实际验证 | 迭代 1 之前安装 Unity 6000.4.0f1 Linux Editor、登录激活并固定 revision；CI 用自托管 runner/GameCI 并准备激活流程 |
| W16 | 文档与遗留 Windows 资产 | `README.md:59`（"Windows Only"）；`RepoDoc/InstallationGuide.md:8`（只写 Unity 6.4 安装，无 Linux 路径/权限说明）；`BRF_SYNC.md:258-267`（`build_sync_standalone.bat` 不在仓库）；`mab_sco_mo_remap_all_with_log.ps1:1-10`；`mb_data_to_json.exe`（无调用）、`mab_sco_unpacked_reindex/raise_height.exe`（无调用）、`python38.dll` | E | 用户无法按文档在 Linux 安装；死代码/未使用二进制增加维护与误判成本 | 迭代 5 清理并更新 README/安装指南；增加 Linux 工具安装/权限脚本 |
| W17 | 死代码中的 `openBrf.exe` | `Assets/MBEditor/Tools/BRFProcces/BRFProcessHandler.cs:30-46`（`executablePath = ""`、检查 `openBrf.exe`，无调用方） | A | 无运行时影响，但注释/错误信息误导移植范围 | 删除或归档 |

### 4.2 可直接用 / 需适配 / 需重写

| 分类 | 内容 | 依据与说明 |
|---|---|---|
| **可直接用（预计无需改动或仅验证）** | 绝大多数 Editor C# 逻辑：JSON 解析/解码器、`BrfDiffEngine`/`JsonDiffEngine`/`TextureDiffEngine`、`MBScritableObjectDataCreator`、场景导出数据组装、Decorator（坡度/曲率/水位计算）、Flora 生成算法、ParticleSystem 生成、Prefab 生成、`BMPLoader`/`PFM/PGM/PPM` 解析、Terrain hash 编解码、Shader GUI 等；内置管线 shader 代码 | 静态检索无 Win32/Registry/DllImport/System.Drawing 依赖（见 3.1 与 4.1）；这些代码只依赖 Unity API 与 `System.IO`。仍需在 Unity 6000.4 Linux 下实际编译和测试确认 |
| **直接可用但已具备 Linux 分支（需验收）** | `MBSCOHelpers.OpenFolder` 的 `UNITY_EDITOR_LINUX` → `xdg-open`；`EditorUtility.RevealInFinder`；`EditorUtility.OpenFolderPanel/SaveFilePanel`；`Map2D` 对 `graphicsUVStartsAtTop`/`Metal` 的判断 | `MBSCOHelpers.cs:517-529`；`Map2D.cs:76-80`。桌面 Linux 可用，无头环境会失败，需加保护 |
| **需适配（小改）** | 工具路径解析（`MBPathHelpers.cs:27-59`）；游戏目录验证（`MBEditorSettings.cs:38`）；统一进程调用与参数传递（4.1 W9）；`cmd.exe` 兜底（W8）；大小写不敏感查找（W10）；Unity 路径归一化（W11）；文件属性（W12）；文档/死代码清理（W16/W17） | 均为 C# 层局部改造，可通过适配层与单测在 Linux/Windows 同时回归 |
| **需替换或重写（外置工具）** | `texconv.exe`、`brf_sync.exe`、`ms_converter.exe`、`mab_sco_unpack/repack.exe`、`TerrainGenerator.exe`；`mb_data_to_json.exe`（删除）；`.ps1`（移除/替换）；`python38.dll`（保留：原 `mab_sco_*.exe` 运行时依赖，迭代 5 真实回归确认不可删除） | 均为 Windows PE/打包产物；见 4.3 的逐项策略。**注意：源码不在本仓库，需先解决"从上游获取源码 + 许可证合规"或"重写"** |

### 4.3 外置工具逐项策略

| 工具 | 推荐策略（优先顺序） | 难度/风险 | 说明 |
|---|---|---|---|
| `mab_sco_unpack` / `mab_sco_repack` | ① 从 Swyter/mab-tools 取 Python 源码，打包为 Linux 下可直接运行的脚本/可执行；② 若接口需调整，在 `MBProcessRunner` 中做适配 | 中/低 | 原工具就是 Python 3.8 冻结；CLI 参数（`<input.sco> -o <dir>`、`<dir> -o <sco> -mo/-ai/-te`）已在 `ScoHelpers.cs:33`、`MBSCOHelpers.cs:314-319,488-513` 明确；开源来源明确 |
| `ms_converter` | ① 将 20 个 converter 脚本移植为 Python 3（若可从 PyInstaller 包恢复则先恢复校验）；② 以 `python3` 脚本+入口脚本方式提供 Linux 工具；③ 输出 JSON 必须与现有 Windows 产物对照 | 高/中 | 原包是 Python 2.7 + PyInstaller；20 个 converter 的输入/输出名在 `MBDataJsonImporter.cs:17-39` 与 `cli_api.md:74-98` 有完整清单；Python 2→3 的编码、排序、字典行为可能导致 JSON 差异，需要 golden baseline |
| `brf_sync` | ① 获取 OpenBRF 衍生（`BRF_NO_QT`/`BRF_NO_GUI` 的无 Qt 子集）源码，在 Linux 用 CMake + g++ 构建；② 若源码不可得则考虑用 C#/Python 基于文档重写 BRF 解析/写出 | 高/高 | `BRF_SYNC.md:269-309` 描述了构建结构（Qt-free、vcglib/nlohmann header-only），说明可移植性较好；但实际源码不在本仓库，是项目最大不确定性 |
| `texconv` | ① 使用 DirectXTex 的 Linux 构建版 `texconv`；② 或仅在 C# 中实现本工具所需子集（读 DDS 头、修正尺寸/mipmap、DDS→PNG 法线） | 中/低 | 使用点仅 `DDSProccesHelpers.cs` 与 `TerrainPalleteHelpers.cs`；DirectXTex 本身跨平台开源，风险低 |
| `TerrainGenerator` | ① 获取源码 Linux 构建；② 或按 `Assets/MBEditor/Documentation/terrain.md`、`ground-specs.md` 与现有 C# 逻辑用 C# 重写，并与 Windows 输出对照 | 高/高 | C# 中已有一部分地形 hash 解析/几何计算（`MBTerrainGeneratorHelpers.cs:196-360`、`WarbandFloraGenerator.cs`），但完整的 `heightmap.txt` 等生成算法仍需源码或对照数据 |
| `mb_data_to_json` | 直接删除（无调用） | 低/低 | `MBPathHelpers.cs:32-35` 定义后全仓无调用；确认外部无依赖后移除 |
| `mab_sco_unpacked_reindex` / `raise_height` / `.ps1` | 删除或归档到 Windows 专用目录；Linux 不依赖 | 低/低 | C# 无调用；`.ps1` 依赖的 `.cmd` 未入库。`python38.dll` 是 `mab_sco_*.exe` 运行时依赖，迭代 5 已恢复保留 |

> **Wine 兜底是否采纳**：本机虽有 Wine，但它是过渡方案而非 Linux 支持目标：32/64 位前缀、性能、许可与 CI 复杂度都高。建议把"原生 Linux 工具"作为验收标准；仅在某个工具源码暂时不可得时，允许用特性开关临时走 Wine，并保留移除计划。

---

## 5. 目标架构与工程原则

按"小步迭代、每轮可验证、先加缝再替换"的原则，不一次性重构：

1. **平台与工具路径解析层（新增）**
   - 例如 `MBToolPlatform` / `MBToolResolver`：集中回答"当前 OS、工具目录、工具可执行路径、是否可执行"。
   - Windows 返回现有 `ExternalTools/.../*.exe`，保持行为不变；Linux 返回 `ExternalTools/linux/...` 下的原生工具（脚本需可执行位）。
   - 支持环境变量/设置覆盖工具目录，便于开发与 CI 注入假工具。
2. **统一外置进程执行器（新增）**
   - `MBProcessRunner`：使用 `ProcessStartInfo.ArgumentList` 传参，统一 `UseShellExecute=false`、stdout/stderr 异步读取、超时 `Kill`、退出码与错误信息格式化；不再拼接带引号的字符串，不再出现 `cmd.exe`。
   - 先以包装器替换现有 10 处调用点（4.1 W9），保持外部行为不变，再逐工具切换 Linux 实现。
3. **路径与文件系统适配**
   - 对外部 M&B 目录（`Modules/<mod>`、`Textures`、`Resource`、`module.ini`、`*.brf`、`*.dds`）采用大小写不敏感查找；工具自身生成的 Unity 资产路径保持统一 `/` 分隔。
   - 提供 `FileSystemUtil` 处理 `FileAttributes`、只读文件、可执行位检测与错误降级。
4. **可测试性接缝**
   - 新增 EditMode 测试程序集（`Assets/MBEditor/Tests/EditMode`）、fixture 目录（不提交受版权保护的大资源，只用工坊可公开的小样本或合成样本）。
   - 外置工具通过 `MBToolResolver`/`MBProcessRunner` 注入，测试可使用 `/bin/echo`、`/bin/false` 与假工具脚本，不依赖 Windows。
5. **渐进替换顺序**
   - 先跑通"纯 C# + 路径/平台层"（迭代 1），再按"Python 系工具（SCO、ms_converter）→ 资产核心（DDS/BRF）→ 地形/场景"移植；每轮都保留 Windows 回归路径，Linux 工具先以独立目录并存，最后再清理 Windows 死资产。

---

## 6. Backlog（按优先级排序）

> 优先级：P0=Linux 基线与阻塞项；P1=用户核心流程；P2=清理/文档/持续质量。规模为粗略工程估算，依赖 Unity 6000.4 Linux 环境就绪。

### P0 — 基础使能

| ID | 用户故事 | 验收标准 | 规模 | 依赖 |
|---|---|---|---|---|
| **UMB-L01** | 作为维护者，我希望所有外置工具路径由统一解析器按操作系统返回，这样 Linux 不再硬编码 `.exe`，Windows 行为不变。 | 1) 业务代码中不再直接散落 `ExternalTools/...*.exe` 字面量，全部经 `MBToolResolver`（或等价类）；2) Linux 解析到 `ExternalTools/linux/<tool>` 并校验存在与可执行位，Windows 仍解析到原 `.exe` 路径；3) 工具缺失时返回可读错误、不抛未处理异常；4) EditMode 单测覆盖 Win/Linux/缺失/不可执行四种分支并在 Linux 通过。 | S（1-2d） | UMB-L03 |
| **UMB-L02** | 作为维护者，我希望外置进程调用统一封装，使用参数列表、超时和统一的错误处理，避免 Linux 下引号/路径/僵尸进程问题。 | 1) 4.1 W9 列出的调用点全部迁移到 `MBProcessRunner`；2) 参数使用 `ArgumentList`，含空格/中文路径的测试通过；3) 超时会 `Kill` 进程并返回可读错误，stdout/stderr 编码在 Linux UTF-8 正常；4) `MBSCOHelpers.ForceCopyFile` 不再调用 `cmd.exe`；5) 单测通过，Windows 既有调用语义不变。 | M（2-4d） | UMB-L03 |
| **UMB-L03** | 作为开发者，我希望在 Linux 上用一条命令完成 Unity 6000.4 工程导入、编译与 EditMode 测试。 | 1) 安装并激活 Unity 6000.4.0f1 Linux Editor（revision `8cf496087c8f`）；2) `Unity -batchmode -nographics -quit -projectPath . -logFile Logs/linux-compile.log` 退出码 0 且日志无 `error CS`；3) 新增 EditMode 测试 asmdef（引用 `MBToolset`、`UnityEngine.TestRunner`、`UnityEditor.TestRunner`），`-runTests -testPlatform EditMode` 输出 XML 且 `failed="0"`；4) 提供 `scripts/linux/verify.sh` 可重复执行并保留日志。 | M（环境搭建 0.5-1d + 测试骨架 1-2d） | 无（前置环境） |
| **UMB-L04** | 作为 Linux 用户，我希望设置页接受原生 Linux 版 Warband 的安装目录，而不是只认 `mb_warband.exe`。 | 1) `MBValidPath()` 接受含 `mb_warband_linux` 或 `mb_warband.exe` 的目录（或等价放宽为 `Modules`+`Textures` 判定）；2) 设置页帮助文本包含 Linux 常见安装路径示例；3) 测试 fixture：仅 `mb_warband_linux` 通过、缺 `Modules`/`Textures` 失败、Windows `mb_warband.exe` 仍通过；4) 在 Linux Unity 中手动选择目录验证。 | S（1d） | UMB-L03 |
| **UMB-L05** | 作为 Linux 用户，我希望工具对外部文件的大小写、只读属性和路径分隔符差异稳健。 | 1) 模块目录、`Textures`、`module.ini`、`*.brf`、`*.dds` 等外部数据查找支持大小写不敏感匹配（新增工具/公开 API）；2) 测试覆盖 `textures`/`Textures`、`module.ini`/`Module.ini`、`.BRF`/`.brf` fixture；3) Linux 下 `TerrainPalleteHelpers.cs:350-361` 与 `MBSCOHelpers.cs:393-403` 的文件属性操作有降级路径且测试通过；4) `MBPathHelpers.ConvertToUnityPath` 等相关路径转换有单测，混合分隔符不产生错误前缀。 | M（2-4d） | UMB-L03 |
| **UMB-L06** | 作为 Linux 用户，我希望在没有外置 `.exe` 的情况下，能在 Linux 上验证一条完整的数据处理闭环。 | 1) 用仓库/测试 fixture 的 JSON（如 `items_full.json` 或 `factions_full.json` 最小样本）经现有 decoder/`MBScritableObjectDataCreator` 生成 `.asset` 成功；2) `MBTerrainGeneratorHelpers.GenerateHash/ParseTerrainCode` roundtrip 测试通过；3) 生成的资产能在 Linux Unity 中用 `AssetDatabase.LoadAssetAtPath` 读回且关键字段非空；4) 同一套断言通过 `verify.sh` 在批处理模式可重复执行。 | M（2-3d） | UMB-L03 |

### P1 — 外置工具与核心流程

| ID | 用户故事 | 验收标准 | 规模 | 依赖 |
|---|---|---|---|---|
| **UMB-L10** | 作为 Linux 用户，我希望 SCO 解包与重打包在 Linux 原生可用，不再依赖 `mab_sco_*.exe` 和 `python38.dll`。 | 1) Linux 下无需 Wine 可执行 `unpack <sco> -o <dir>` 与 `repack <dir> -o <sco> -mo/-ai/-te`；2) 样本 SCO 做 `unpack→repack→unpack` 后关键数据与原解包一致；3) `ScoHelpers.ExtractSco`、`MBSceneDataManager.UnpackSCO/RepackSCO`、`ExportTab` 走解析器并能成功；4) 退出码/stderr 通过 `MBProcessRunner` 可读呈现；5) 单测/CLI smoke 纳入 `verify.sh`（有样本时）。 | M（2-4d） | UMB-L01/L02，获取 mab-tools 源码 |
| **UMB-L11** | 作为 Linux 用户，我希望模块数据 Python→JSON 转换在 Linux 原生可用，这样模块导入不再卡在外置 `.exe`。 | 1) Linux 原生工具支持 `--list --json`、`--all`、`--converter/--source/--output/--filename/--quiet`；2) 在样本 Module_system 上 20 个 converter 全部 `success`（或按仓库实际支持的 20 项全通过）；3) 与 Windows 基线 JSON 做结构/条目数/关键字段 diff，无未解释差异；4) `MBModuleImportWizard.cs:1337-1452` 与 `BrfSyncExecutor.cs:167-269` 走解析器并保留 60s 超时保护；5) CLI smoke 测试通过。 | L（4-7d） | UMB-L01/L02，获取/重写 20 个 converter |
| **UMB-L12** | 作为 Linux 用户，我希望 BRF 同步（扫描/导出/导入）在 Linux 原生可用。 | 1) Linux 原生 `brf_sync info/export/import` 可用；2) 样本 BRF 的 `data.json` schema 与 Windows 输出一致，OBJ/SMD 数值在明确容差内一致；3) `BRFSyncHandler` 在 Linux Unity 中完成 `InfoBRF`/`ExportBRF` 流程且无 `.exe` 报错；4) 与 `BrfDiffEngine`/`BrfSyncExecutor` 的联动测试通过；5) 无 Wine。 | L/XL（5-10d，取决于源码获取） | UMB-L01/L02，OpenBRF 源码 |
| **UMB-L13** | 作为 Linux 用户，我希望 DDS 尺寸/mipmap 修复与 DDS→PNG 法线转换在 Linux 可用，从而模块导入与地形调色板不失败。 | 1) Linux 原生实现处理样本 DDS（尺寸不是 4 的倍数、mipmap 数量不符）后输出正确的 DDS/PNG；2) 法线贴图转 PNG 后 `TextureImporter.textureType = NormalMap` 生效；3) 与 Windows `texconv` 基线比较尺寸、格式、像素/通道一致；4) `DDSPostprocessor.Procces`、`TerrainPalleteHelpers.DDSToPNG` 路径无 `texconv.exe` 依赖；5) Linux 单测通过。 | M（2-4d） | UMB-L01/L02 |
| **UMB-L14** | 作为 Linux 用户，我希望地形 Hash 生成工具在 Linux 可用，从而场景导入和地形重建可运行。 | 1) Linux 原生 `ExtractHashData(hash, outDir, floraJson)` 生成 `heightmap.txt`/`mesh.txt`/`normals.txt`/`layers_info.txt` 及各 ground `.txt`；2) 与 Windows 基线逐文件数值一致（或记录明确容差）；3) `MBSceneImporter.cs:768`、`MBSceneDataManager.cs:955`、`MBRegenerationHelper.cs:904` 在 Linux 下调用成功；4) 若改为 C# 重写，需保留 CLI 兼容或同步改调用方并有对照测试。 | L/XL（4-10d，取决于源码获取） | UMB-L01/L02 |
| **UMB-L15** | 作为 Linux 用户，我希望使用模块导入向导在 Linux 上完成一个模块的完整导入。 | 1) 在样本 Native 或自定义模块（含 Module_system、BRF、Textures、module.ini）上从零完成向导导入，日志无 `.exe not found`/`not found at` 类错误；2) 生成的 ScriptableObject/Material/Prefab/JSON 资产可正常加载；3) 与 Windows 基线的资产清单/关键数据对照一致；4) 重启 Unity 后资产仍可用（无丢失引用）。 | L（3-5d 联调，依赖前置项） | L10/L11/L12/L13 |
| **UMB-L16** | 作为 Linux 用户，我希望场景导入、SCO 解包/重打包与场景导出在 Linux 上端到端可用。 | 1) 样本场景在 Linux 上完成导入（含 SCO 解包与地形数据生成）；2) 修改/保持数据后 `RepackSCO` 与导出 props/json 成功；3) 与 Windows 基线对照（数据 diff/容差）；4) 场景编辑器各 tab 打开无平台异常；5) 手工 GUI 验收记录截图/日志。 | L（3-5d 联调） | L10/L14 |

### P2 — 清理、文档与持续质量

| ID | 用户故事 | 验收标准 | 规模 | 依赖 |
|---|---|---|---|---|
| **UMB-L20** | 作为维护者，我希望清理未使用的 Windows 二进制和死代码，减少误判与维护负担。 | 1) 删除或移出 Linux 路径的 `mb_data_to_json.exe`、`mab_sco_unpacked_reindex/raise_height.exe`、`.ps1`、`python38.dll`（确认仓库外无引用）；2) 删除 `BRFProcessHandler.cs` 或明确标记废弃并移除 `MBPathHelpers.MBDataJsonConverterPath()`；3) Windows 现有功能仍可构建/调用；4) 全仓 grep 不再出现业务代码直引 `.exe`（Windows 适配层与文档示例除外）。 | S（1-2d） | L10-L14 |
| **UMB-L21** | 作为 Linux 用户，我希望按文档完成安装、工具权限设置并了解已知限制。 | 1) `README.md`、`RepoDoc/InstallationGuide.md` 更新 Linux 支持状态、Unity 6000.4 Linux 安装、原生 `mb_warband_linux`/Proton 路径说明；2) 提供 `scripts/linux/setup-tools.sh` 或等价安装脚本：给 Linux 工具设置可执行位并做依赖检查；3) 文档列出已知限制与故障排查；4) 按文档从干净 Linux 环境复现一次。 | S（1-2d） | L10-L14 |
| **UMB-L22** | 作为维护者，我希望每次提交都自动在 Linux 上编译并跑测试，同时保留 Windows 回归检查。 | 1) CI 配置（Linux runner/GameCI 或自托管 Unity 6000.4 runner）运行 `verify.sh`：编译 + EditMode 测试 + 可用的工具 smoke；2) 保留 Windows 检查步骤或发布前手动 checklist；3) 测试失败时日志/结果 XML 可下载；4) 主分支绿灯标准明确。 | M（2-4d） | L03、L10-L14 |
| **UMB-L23** | 作为用户，我希望在 Linux 桌面/GPU 环境下着色器、Compute Shader 与渲染相关功能表现一致。 | 1) 在带 GPU 的 Linux 桌面验证内置管线 shader 编译无错、`HatchlingErosion`/`TintComposite` compute 可运行；2) 记录 Linux 下 `-nographics` 不覆盖的项目清单与手工验收步骤；3) 关键场景截图/输出与 Windows 对照无未解释差异；4) 失败时有无 GPU 降级提示。 | M（2-3d） | UMB-L03、L14/L16 |
| **UMB-L24** | 作为维护者，我希望外置工具错误在 Linux 下可诊断且批处理稳定。 | 1) 所有工具失败时 Unity Console 显示工具名、命令、退出码、stderr 摘要；2) 批量操作（如 `ExportAllBRFs`）不遗留僵尸进程、可取消/超时；3) 含空格、中文、长路径与只读文件的测试通过；4) 单测覆盖 `MBProcessRunner` 错误路径。 | S/M（1-3d） | UMB-L02 |

---

## 7. 迭代与里程碑划分

> 每个迭代结束都必须有一个**可在 Linux 上演示/验证的增量**；Windows 既有路径不回归。迭代 0 已完成（本轮）。

| 迭代 | 主题/目标 | 覆盖 Backlog | 退出标准（可验证） | 里程碑 |
|---|---|---|---|---|
| **Iteration 0**（已完成） | 现状调研、兼容性评估、迭代计划、配置 `upstream` | 本任务 | 文档产出；`upstream` 配置完成且未破坏本地改动 | M0 计划基线 |
| **Iteration 1** | **Linux 可运行骨架（最小可验证闭环）** | L03、L01、L02、L04、L05、L06 | Linux Unity 6000.4 批处理编译 0 错误；EditMode 测试全绿；设置页接受 Linux 目录 fixture；JSON→SO 与 hash roundtrip 最小闭环跑通；预检菜单显示工具解析状态；**不依赖任何 Windows `.exe`** | M1 Linux 基线可运行 |
| **Iteration 2** | **Python 系外置工具原生化**（SCO + 数据转换） | L10、L11 | Linux 无 Wine 下 SCO unpack/repack 与 20 类 JSON 转换 CLI 成功并与基线一致；Unity 内 SCO 调用与 wizard JSON 步骤走新解析器 | M2 模块数据 + SCO 可用 |
| **Iteration 3** | **资产管线核心原生化**（DDS + BRF） | L13、L12 | Linux 下 DDS 修复/转换与 BRF `info/export/import` 成功并对齐基线；BRF Synchronizer 扫描/导出在 Linux Unity 可跑 | M3 资产导入可用 |
| **Iteration 4** | **地形与场景链路原生化** | L14、L16（以及 L15 的联调准备） | Linux 下 `ExtractHashData` 输出与基线一致；样本场景可导入、修改并 Repack/导出 | M4 场景编辑可用 |
| **Iteration 5** | **端到端导入导出 + 发布质量** | L15、L20、L21、L22、L23、L24 | 样本模块从零完成向导导入；Linux 文档/setup 脚本/CI 可用；GPU/Shader 验证记录；遗留 Windows 资产清理完成；发布候选验收 | M5 Linux Beta / 可发布 |

---

## 8. 第一个迭代（Iteration 1）具体范围

### 8.1 目标（Definition of Done）

在 Linux 上**不依赖任何 Windows `.exe`** 就能：打开 Unity 6000.4 工程并零错误编译 → 运行 EditMode 测试 → 在设置页验证 Linux Warband 目录 → 用纯 C# 完成一条最小数据处理闭环（JSON fixture → ScriptableObject 资产；terrain hash 编解码）→ 通过"预检"界面看到每个外置工具在 Linux 的解析状态与缺失提示。

### 8.2 In Scope（范围内）

1. **环境与测试骨架（L03）**
   - 安装/配置 Unity 6000.4.0f1 Linux Editor 与许可证；固定 revision 与包缓存/网络访问说明。
   - 新增 `Assets/MBEditor/Tests/EditMode` 与测试 asmdef；`scripts/linux/verify.sh` 封装编译检查、测试运行、日志收集。
2. **平台与工具解析层（L01）**
   - 新增平台/工具解析类：返回 `Textures` 等目录、`ExternalTools` 根、各工具在当前 OS 的可执行路径；Linux 指向 `ExternalTools/linux/`（本轮可先返回"缺失"但必须结构化）；Windows 保持现有路径。
   - `MBPathHelpers` 的 `TexConvPath`/`BRFSyncToolPath`/`MBSco*ToolPath`/`MBTerrainGeneratorToolPath` 改为委托解析器（不改变 Windows 返回结果）。
   - 移除未使用路径方法前先确认调用方（`MBDataJsonConverterPath` 可在本轮保持或以警告标记）。
3. **统一进程执行器（L02）**
   - 新增 `MBProcessRunner`（`ArgumentList`、异步 stdout/stderr、超时终止、错误格式化），并替换现有调用点（至少 `BRFSyncHandler`、`DDSProccesHelpers`、`ScoHelpers`、`MBSCOHelpers`、`MBTerrainGeneratorHelpers`、`MBModuleImportWizard`、`BrfSyncExecutor`、`TerrainPalleteHelpers`）。
   - `MBSCOHelpers.ForceCopyFile` 去除 `cmd.exe` 分支。
   - 单元测试用 `/bin/echo`、`/bin/false`、睡眠脚本验证参数/成功/失败/超时。
4. **Linux 游戏目录验证（L04）**
   - `MBEditorSettings.MBValidPath()` 支持 `mb_warband_linux` 或放宽到 `Modules`+`Textures`；设置页帮助文本增加 Linux 路径示例；单测覆盖 fixture。
5. **路径与文件系统适配（L05）**
   - 新增大小写不敏感查找辅助，并接入关键入口：模块目录扫描（`MBModuleImporterWindow.cs:211-232`）、`Textures` 目录定位（`MBModuleImportWizard.cs:871` 等）、`module.ini`/`data.json` 探测、`*.brf`/`*.dds` 枚举。
   - `TerrainPalleteHelpers.cs:350-361`、`MBSCOHelpers.cs:393-403` 的 Unix 文件属性降级。
   - 路径归一化单测。
6. **纯 C# 最小闭环（L06）**
   - 准备最小 JSON fixture（例如只含 2-3 条记录的 `items_full.json` 或 `factions_full.json`，来源需可合法入库或由测试动态生成），调用现有 decoder/创建逻辑生成资产并通过 `AssetDatabase` 读回断言。
   - 地形 hash `GenerateHash`→`ParseTerrainCode`→`GenerateHash` roundtrip 测试。
7. **Linux 预检诊断（支撑演示）**
   - 添加菜单/窗口（如 `MBToolset/Diagnostics/Linux Preflight`）或测试入口：显示 OS、Unity 版本、Warband 路径验证结果、每个外置工具的解析路径与状态（存在/可执行/缺失），以及本轮已知未移植工具清单；不实际调用工具，不抛异常。
8. **文档**
   - 本计划文档入库；新增/更新 `docs/linux/iteration-1-verification.md`（验证命令、预期输出、当前限制：无 Unity 6000.4 环境时如何补齐）。

### 8.3 Out of Scope（本轮迭代不做）

- 不移植/不调用 `ms_converter`、`mab_sco_*`、`brf_sync`、`texconv`、`TerrainGenerator`（留到迭代 2-4）。
- 不实现模块导入/场景导入/导出的 Linux 端到端流程。
- 不清理仓库中的 Windows 二进制（留到迭代 5），避免影响 Windows 现有路径。
- 不做 UI 视觉重设计、不调整着色器/compute 实现。

### 8.4 验收演示脚本（Iteration 1 结束时执行）

1. `bash scripts/linux/verify.sh`：Unity 6000.4.0f1 批处理导入/编译退出码 0，日志无 `error CS`；EditMode 测试 XML `failed="0"`。
2. 演示测试用例输出：Linux 路径/工具解析、Unix 进程执行器、`MBValidPath` fixture、大小写不敏感查找、JSON→资产、hash roundtrip 全部通过。
3. 在 Linux Unity 打开 `MBToolset/Diagnostics/Linux Preflight`：显示 Linux 平台、Unity 6000.4.0f1、Warband 路径有效（fixture 目录含 `mb_warband_linux`）、5 组外置工具解析为"缺失/Linux 未安装"的清晰表格，无异常。
4. 产出的 ScriptableObject 资产可在 Project 窗口看到并加载，字段与 fixture 对应。

---

## 9. 风险登记与缓解

| 风险 | 概率/影响 | 证据/原因 | 缓解措施 |
|---|---|---|---|
| R1 外置工具源码缺失，无法原生移植 | 高/高 | 仓库仅有 PE 二进制与文档（`git ls-files` 无 `.cpp/.py` 源码；`BRF_SYNC.md:247-309` 仅描述构建结构） | 每个工具迭代第一步先取上游源码/确认许可证；`brf_sync` 查 OpenBRF 衍生来源，`ms_converter` 查转换器来源，`mab_sco` 用 Swyter/mab-tools，`TerrainGenerator` 查 cmpxchg8b/Swyter 来源；源码不可得时再评估 C# 重写或临时 Wine 开关 |
| R2 无 Unity 6000.4 Linux Editor/许可证阻塞验证 | 高/高 | 本机只有空 2022.3.62f3c1 目录，无许可证 | 迭代 1 前安装 Unity Hub Linux + 6000.4.0f1（revision `8cf496087c8f`）并登录激活；准备 CI 自托管/GameCI 许可证激活方案；锁定版本并使用 `-batchmode` |
| R3 Python 2.7 → Python 3 转换产物 JSON 漂移 | 中/高 | `ms_converter.exe`/由 PyInstaller Python 2.7 打包；`mb_data_to_json.exe` 为 py2exe Python 2.7；Python 2/3 编码/排序/数字格式差异 | 先制作 Windows 输出 golden 样本，逐 converter 做字段/条目/数值 diff；固定排序与 UTF-8；CI 自动对比 |
| R4 大小写敏感导致外部资源找不到 | 高/中 | `MBModuleImportWizard.cs:871`、`BRFSyncHandler.cs:89` 等按精确名匹配 | L05 的统一大小写不敏感解析 + fixture 测试 + 真实模块人工验证 |
| R5 GPU/Vulkan/OpenGL 与 D3D 差异 | 中/中 | Compute Shader（Erosion/Tint）与 surface shader 仅 Windows 验证过；`-nographics` 不覆盖 | L23 专门带 GPU Linux 桌面验证；纯逻辑测试与 GPU 测试分离；记录已知限制 |
| R6 Unix 文件权限/属性/可执行位 | 中/中 | `File.SetAttributes`、`FileAttributes.ReadOnly`、Linux 工具需要 `+x` | L05/L21：降级实现、安装脚本设置 `chmod +x`、预检报告检查可执行位 |
| R7 进程参数/引号/超时行为差异 | 中/中 | 10+ 处字符串拼参数（W9）；`WorkingDirectory` 可能为空/为 `/` | L02 统一 `ArgumentList` 与超时；含空格/中文/长路径测试 |
| R8 Windows 回归被破坏 | 中/高 | 双平台共用同一套 C# 调用点 | 平台解析器保持 Windows 原路径；每轮保留 Windows 编译检查/手动 checklist；不删除旧 `.exe` 直到对应 Linux 路径稳定 |
| R9 包还原/网络依赖失败 | 低/中 | git 依赖 `com.chaser324.unity-wireframe`（`Packages/manifest.json:3`）；Unity 官方包需网络 | 预拉包/缓存；CI 固定 lockfile（`Packages/packages-lock.json` 已入库）；文档说明网络要求 |
| R10 范围蔓延/一次大改 | 中/高 | 88k 行代码 + 6 组外部工具 + 场景/地形/图形链路 | 按第 7 节小步迭代；每轮单一可演示目标；先加适配层再逐工具替换；不追求首轮全功能 |
| R11 私有/受版权测试资源无法入库 | 中/中 | M&B 模块、BRF、SCO、DDS 资源受版权保护 | 编写合成最小 fixture（构造合法 DDS/SCO/JSON 头与几何）或由测试脚本参数指定本地样本；大样本不入库 |

---

## 10. Linux 上的验证方式

### 10.1 环境准备（当前缺口）

- 安装 Unity Hub Linux 与 **Unity 6000.4.0f1** Linux Editor（revision `8cf496087c8f`，与 `ProjectSettings/ProjectVersion.txt` 一致）。
- 用 Unity 账号登录激活许可证（个人/团队许可证均可）；无头 CI 需按 Unity 官方方式准备激活。
- 首次打开工程需能访问 Unity 包仓库与 GitHub（`com.chaser324.unity-wireframe` git 依赖）。
- 本机当前**未完成**上述安装：无法声称任何 Unity 编译/测试已验证；需要先补齐。

### 10.2 编译与 EditMode 测试命令（Iteration 1 起）

```bash
# 1) 批处理打开工程并编译（首次会导入包，耗时较长）
<UNITY_6000_4_LINUX>/Editor/Unity \
  -batchmode -nographics -quit \
  -projectPath "$PWD" \
  -logFile "$PWD/Logs/linux-compile.log"

# 检查编译错误
grep -nE "error CS|Scripts have compiler errors" "$PWD/Logs/linux-compile.log" && exit 1

# 2) 运行 EditMode 测试并输出 XML
<UNITY_6000_4_LINUX>/Editor/Unity \
  -batchmode -nographics \
  -projectPath "$PWD" \
  -runTests -testPlatform EditMode \
  -testResults "$PWD/TestResults/editmode.xml" \
  -logFile "$PWD/Logs/linux-tests.log"

# 3) 断言结果
grep -q 'failed="0"' "$PWD/TestResults/editmode.xml"
```

> 若运行环境有显示器/GPU，去掉 `-nographics` 或在 `xvfb-run` 下运行桌面相关检查；Compute/Shader 验证需要真实 GPU 驱动，见 L23。

### 10.3 单元测试设计（Iteration 1 必须覆盖）

- **平台/工具解析**：Windows/Linux 路径选择、缺失、无执行权限。
- **`MBProcessRunner`**：`/bin/echo` 参数含空格/中文；`/bin/false` 非零退出；超时终止；stderr 捕获；无僵尸进程。
- **游戏目录验证**：`mb_warband_linux` fixture 通过；`mb_warband.exe` fixture 通过（Windows 兼容）；缺目录/缺 `Modules` 失败。
- **大小写与路径**：`textures`/`Textures`、`module.ini`/`Module.ini`、`.BRF`/`.brf`；`Application.dataPath` 相对路径转换。
- **文件属性**：只读文件删除/覆盖在 Linux 不抛未处理异常。
- **纯 C# 闭环**：JSON fixture → ScriptableObject（字段断言）；地形 hash roundtrip。

### 10.4 外置工具 smoke（迭代 2-4 逐项加入）

每个工具移植后，在 Linux 上以样本运行并保存输出到 `/tmp/umb-smoke/...`，再与 Windows 基线 diff：

```bash
# SCO
mab_sco_unpack /path/sample.sco -o /tmp/umb-sco-out
mab_sco_repack /tmp/umb-sco-out -o /tmp/umb-repacked.sco -mo repack -ai repack -te repack

# Module System 转换
ms_converter --list --json
ms_converter --all --source /path/Module_system --output /tmp/umb-json --json --quiet

# BRF
brf_sync info /path/sample.brf /tmp/umb-brf-info
brf_sync export /path/sample.brf /tmp/umb-brf-export
brf_sync import /tmp/umb-brf-export /tmp/umb-rebuilt.brf

# DDS（替换实现同样接受等价参数）
texconv -m 9 -keepcoverage 1.0 -y -o /tmp/umb-dds /path/sample.dds
texconv /path/sample.dds -ft png -srgb -y -o /tmp/umb-dds -nologo

# TerrainGenerator
TerrainGenerator /tmp/umb-terrain 0x<样本hash> --flora --flora-json --flora-db /path/flora_full.json
```

**基线对比**：记录 Windows 端同一输入的输出（JSON schema/条目数、OBJ/SMD 数值容差、DDS 尺寸/像素、地形 txt 数值）；基线样本文件大时放在仓库外制品存储，仓库内只保留小型合成 fixture。

### 10.5 手工 GUI 验收清单（桌面 Linux）

- `MBToolset/Settings`：选择原生 Linux Warband 目录，路径验证通过；帮助文案正确。
- 打开 `MBToolset/Import Module`、`MBToolset/MB Editor`、`MBToolset/Sync/BRF Synchronizer`、`MBToolset/Sync/Scene Synchronizer` 不出现平台异常。
- `OpenFolder` 通过 `xdg-open` 打开文件管理器；`RevealInFinder` 定位文件（无桌面环境时应降级提示而非崩溃）。
- 场景编辑器 Compute Shader / 地形工具在 GPU 环境可用（L23）。
- 记录测试 Unity 版本、Linux 发行版、GPU/驱动、截图与日志。

---

## 11. 前置条件与待决事项

1. **Unity 6000.4.0f1 Linux Editor 安装与许可证**：迭代 1 验证前必须解决（本机当前缺失）。需要用户确认是否由用户登录 Unity Hub 激活许可证（凭据/登录由用户本人完成）。
2. **外置工具源码获取与许可**：需要确认/提供 `brf_sync`（OpenBRF 衍生）、`ms_converter`（20 个 converter）、`TerrainGenerator` 的可用源码或授权；`mab_sco` 取 Swyter/mab-tools 开源代码、`texconv` 取 DirectXTex 开源代码。若某些源码确实不可得，需要在"按文档重写"与"临时 Wine 兼容"之间做取舍（建议默认原生重写，Wine 仅作为可选降级）。
3. **测试样本**：需要可合法使用的样本模块/BRF/SCO/地形文件（或由用户提供本地路径用于 smoke）；仓库内使用合成最小 fixture。
4. **Windows 回归环境**：保留一台 Windows 或 Windows Unity CI，用于每轮对照与发布前检查。

---

## 12. 参考与证据索引

- 仓库现状与文档：`README.md`、`RepoDoc/InstallationGuide.md`、`CHANGELOG.md`、`ProjectSettings/ProjectVersion.txt`、`Packages/manifest.json`、`Packages/packages-lock.json`。
- 路径与工具解析：`Assets/MBEditor/Helpers/MBPathHelpers.cs`、`Assets/MBEditor/Core/Settings/MBEditorSettings.cs`、`Assets/MBEditor/Core/Settings/MBEditorSettingsWindow.cs`。
- 外置进程调用：`Assets/MBEditor/Tools/BRFProcces/BRFSyncHandler.cs`、`BrfSyncExecutor.cs`、`BRFProcessHandler.cs`、`Assets/MBEditor/Module/ModuleData/Utils/MBModuleImportWizard.cs`、`Assets/MBEditor/Tools/SceneEditor/Splatmap/MBSCOHelpers.cs`、`Assets/MBEditor/Tools/SceneEditor/ScoHelpers.cs`、`Assets/MBEditor/Tools/SceneEditor/MBTerrainGeneratorHelpers.cs`、`Assets/MBEditor/Helpers/DDSProccesHelpers.cs`、`Assets/MBEditor/Helpers/TerrainPalleteHelpers.cs`。
- 外置工具说明：`Assets/MBEditor/ExternalTools/BrfSync/BRF_SYNC.md`、`Assets/MBEditor/ExternalTools/Converters/docs/cli_api.md`。
- 图形/地形文档：`Assets/MBEditor/Documentation/README.md`、`terrain.md`、`ground-specs.md`、`shaders.md`；`ProjectSettings/GraphicsSettings.asset`。
- 外部事实参考：Steam 启动配置显示 Warband Linux 可执行文件为 `mb_warband_linux`（https://steamraw.com/app/48700/mount-blade-warband）；Unity 发布页列出 Unity Editor Linux (X86_64) 下载（https://unity.cn/release-notes/full/6000/6000.0.4f1）。
