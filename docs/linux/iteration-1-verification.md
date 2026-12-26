# 迭代 1 验证指南（Linux 可运行骨架）

> 对应计划：`docs/linux-compatibility-plan.md` 第 8 节 Iteration 1  
> 覆盖 Backlog：UMB-L03（环境与测试骨架）、UMB-L01（工具路径解析）、UMB-L02（统一进程执行器）、UMB-L04（Linux Warband 目录验证）、UMB-L05（大小写/路径/文件属性）、UMB-L06（纯 C# 最小闭环）以及 Linux 预检入口  
> 本文档记录当前真实环境状态、验证步骤、预期输出与待 Unity 环境就绪后补跑的项目。

---

## 1. 当前环境状态（2026-12-26 本轮执行时）

| 项目 | 状态 | 说明 |
|---|---|---|
| Unity 6000.4.0f1 Linux Editor（revision `8cf496087c8f`） | **未安装** | 执行开始时本机只有空目录 `~/Unity/Hub/Editor/2022.3.62f3c1`，Unity Hub 正在下载 2022.3 包 |
| Unity 许可证 | **待确认** | 需用户本人通过 Unity Hub 确认并激活许可证；本轮未发起登录/激活 |
| 迭代 1 代码 / 测试 / 脚本 / 文档 | **已完成** | 全部改动位于分支 `feat/auto-20261226-cb89898d` 的独立工作树 |
| 批处理编译与 EditMode 测试 | **待 Unity 环境就绪后执行** | 本轮未运行 Unity，不能声称编译/测试通过 |

> 约束：不自行安装/激活 Unity，不索取账号凭据；用户安装并激活 Unity 6000.4.0f1 后，按第 3 节执行即可补齐验证。

---

## 2. 本轮验证覆盖的测试程序集与用例

测试程序集：`Assets/MBEditor/Tests/EditMode/MBToolset.Tests.EditMode.asmdef`（引用 `MBToolset`、`UnityEngine.TestRunner`、`UnityEditor.TestRunner`，Editor 平台，`UNITY_INCLUDE_TESTS`）。

| 测试文件 | 覆盖内容 | 对应 Backlog |
|---|---|---|
| `MBToolResolverTests.cs` | Windows 路径与旧布局逐字一致；Linux 解析到 `ExternalTools/linux/<tool>`；`MBTOOLSET_TOOLS_DIR` 环境变量覆盖；缺失/不可执行/可执行状态；`ResolveAll` | UMB-L01 |
| `MBProcessRunnerTests.cs` | `ArgumentList` 传递空格/中文参数；`/bin/false` 非零退出；stderr 与退出码；超时 Kill 且无僵尸进程；`WorkingDirectory`；中文目录与脚本路径；缺失工具/无 +x 的可读错误（仅 `UNITY_EDITOR_LINUX`） | UMB-L02 |
| `MBEditorSettingsTests.cs` | `mb_warband_linux` 通过；`mb_warband.exe` 通过；大小写变体 `MB_WARBAND_LINUX`/`modules`/`textures` 通过；缺可执行文件/缺 `Modules`/缺 `Textures`/路径不存在/空路径失败 | UMB-L04 |
| `MBFileSystemUtilTests.cs` | 大小写不敏感目录/文件查找（`textures`/`Textures`、`Module.ini`/`module.ini`）；`*.brf`/`*.dds` 大小写枚举；通配符匹配；`ConvertToUnityPath`/`FullToUnityPath` 混合分隔符与相对路径；只读文件删除；`ForceCopyFile` 覆盖只读文件 | UMB-L05 |
| `MBClosedLoopTests.cs` | 合成 fixture `items_full.json`/`factions_full.json` 经现有 decoder 解码；经 `MBScritableObjectDataCreator.ImportJsonFileIntoModule` 生成 `.asset` 并用 `AssetDatabase.LoadAssetAtPath` 读回断言关键字段；地形 Hash `GenerateHash → ParseTerrainCode → GenerateHash` roundtrip（含高位标志位） | UMB-L06 |
| `MBPreflightTests.cs` | `MBPreflightDiagnostics.Collect` 列出全部工具状态与已知限制、Warband fixture 验证、可执行 Linux 工具状态；不调用任何外置工具 | 预检入口 |

### 合成 fixture

- `Assets/MBEditor/Tests/EditMode/Fixtures/items_full.json`：2 条合成物品（剑、面包），非游戏原始数据。
- `Assets/MBEditor/Tests/EditMode/Fixtures/factions_full.json`：2 条合成阵营记录。
- 测试运行时会创建临时目录（`Path.GetTempPath()`）和 `Assets/MBModules/LinuxClosedLoop_<随机>/...` 资产，并在 `finally` 中清理；不提交任何受版权保护的游戏资源（风险 R11）。

---

## 3. Unity 环境就绪后的验证步骤

### 3.1 安装与激活（用户本人完成）

1. 通过 Unity Hub 安装 **Unity 6000.4.0f1** Linux Editor（revision `8cf496087c8f`，见 `ProjectSettings/ProjectVersion.txt`）。
2. 在 Unity Hub 登录并激活许可证（个人/团队许可证均可）。
3. 确认编辑器二进制路径存在且可执行，例如：

```bash
ls -l ~/Unity/Hub/Editor/6000.4.0f1/Editor/Unity
```

首次打开工程需能访问 Unity 包仓库与 GitHub（`com.chaser324.unity-wireframe` git 依赖），首次导入耗时较长。

### 3.2 一条命令执行编译 + EditMode 测试

在仓库/工作树根目录执行：

```bash
bash scripts/linux/verify.sh
```

- 脚本默认查找 `~/Unity/Hub/Editor/6000.4.0f1/Editor/Unity`、`/opt/Unity/Hub/Editor/6000.4.0f1/Editor/Unity`、`/opt/unity/editors/6000.4.0f1/Editor/Unity`。
- 可用 `UNITY_PATH=/path/to/Editor/Unity bash scripts/linux/verify.sh` 指定其他安装路径。
- 找不到编辑器时脚本退出码为 `2` 并列出已检查路径，不会伪造通过。

脚本执行：

1. 批处理编译：
   ```bash
   "$UNITY" -batchmode -nographics -quit -projectPath "$PWD" -logFile "$PWD/Logs/linux-compile.log"
   ```
   要求退出码 0 且 `Logs/linux-compile.log` 中无 `error CS` / `Scripts have compiler errors`。
2. EditMode 测试：
   ```bash
   "$UNITY" -batchmode -nographics -projectPath "$PWD" -runTests -testPlatform EditMode \
     -testResults "$PWD/TestResults/editmode.xml" -logFile "$PWD/Logs/linux-tests.log"
   ```
   要求 `TestResults/editmode.xml` 存在且包含 `failed="0"`。

### 3.3 预期输出

```
[verify] PASS: compile 0 errors, EditMode tests failed="0"
[verify] Logs: Logs/linux-compile.log Logs/linux-tests.log
[verify] Results: TestResults/editmode.xml
```

### 3.4 Unity 内手工验收

1. 打开工程，菜单选择 **MBToolset/Diagnostics/Linux Preflight**：
   - 显示 Platform = Linux、Unity Version = 6000.4.0f1、Project Version = `6000.4.0f1 (8cf496087c8f)`。
   - 5 组外置工具（texconv、brf_sync、ms_converter、mab_sco_unpack/repack、TerrainGenerator，另有未使用的 mb_data_to_json）显示 Missing/Not executable/Available 状态与路径；默认未安装 Linux 工具时全部为 Missing，不抛异常、不调用工具。
   - 若把 Warband 原生 Linux 目录（含 `mb_warband_linux`、`Modules`、`Textures`）填入 **MBToolset/Settings**，预检显示 Warband Valid = True。
2. **MBToolset/Settings**：
   - 选择一个仅含 `mb_warband_linux` + `Modules` + `Textures` 的目录应验证通过；帮助文本含 Linux 路径示例（`~/.steam/steam/steamapps/common/MountBlade Warband` 等）。
   - 旧的仅含 `mb_warband.exe` 目录仍应验证通过。
3. 可选：把测试生成的 `.asset` 临时保留（不建议提交），在 Project 窗口确认 Items/Factions 资产及字段可见。

---

## 4. 待 Unity 环境就绪后补跑的验证清单

- [ ] 批处理编译退出码 0、`Logs/linux-compile.log` 无 `error CS`（UMB-L03）。
- [ ] EditMode 测试 `TestResults/editmode.xml` `failed="0"`，覆盖上表全部用例（UMB-L01/L02/L04/L05/L06 + 预检）。
- [ ] 确认在 Unity 6000.4 Linux 下 `ProcessStartInfo.ArgumentList` 与 libc `access(2)` P/Invoke 编译/运行正常。
- [ ] 打开 **MBToolset/Diagnostics/Linux Preflight** 确认界面无异常。
- [ ] 在 **MBToolset/Settings** 手动选择原生 Linux Warband 目录验证通过（UMB-L04 第 4 条）。
- [ ] 将本次运行日志（`Logs/linux-compile.log`、`Logs/linux-tests.log`、`TestResults/editmode.xml`）归档到本轮交付记录。

> 若运行批处理时出现 `UNITY_EDITOR_LINUX` 未定义导致 `IsExecutable` 走 fallback 分支，请检查测试 asmdef 的 `includePlatforms: ["Editor"]` 与编辑器平台；正常情况下 Unity Linux Editor 会定义 `UNITY_EDITOR_LINUX`。

---

## 5. 当前限制与后续迭代

- 本轮**不移植** `texconv`、`brf_sync`、`ms_converter`、`mab_sco_unpack/repack`、`TerrainGenerator`；它们在 Linux 上解析为 `Assets/MBEditor/ExternalTools/linux/<tool>`，默认不存在时由 `MBProcessRunner` 返回可读错误。移植排期见计划迭代 2–4。
- 不执行 Windows `.exe`，已移除 `MBSCOHelpers.ForceCopyFile` 的 `cmd.exe` 兜底，也不再依赖 shell 复制。
- 保持 Windows 既有行为：`MBToolResolver` 在 Windows 仍返回原 `ExternalTools/.../*.exe` 绝对路径，调用语义不变。
- 着色器/Compute Shader（HatchlingErosion / TintComposite）需要带 GPU 的桌面 Linux 验证（UMB-L23），不在本轮 `-nographics` 覆盖范围。
- Windows 二进制清理（UMB-L20）、安装/工具脚本（UMB-L21）、CI（UMB-L22）留待后续迭代。
