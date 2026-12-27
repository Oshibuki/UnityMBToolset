# 迭代 2 验证指南（Python 系外置工具原生化：SCO + ms_converter）

> 对应计划：`docs/linux-compatibility-plan.md` 第 7 节 Iteration 2  
> 覆盖 Backlog：**UMB-L10**（SCO unpack/repack Linux 原生）、**UMB-L11**（20 个模块数据 converter Linux 原生）  
> 验证环境：Deepin 25（Linux x86_64）、Python 3.12.13、Unity **6000.6.12f1**  
> 日期：2026-12-26

---

## 1. 结论与真实验证结果

| 项目 | 状态 | 证据 |
|---|---|---|
| SCO 原生工具 | **通过**：`ExternalTools/linux/mab_sco_unpack`、`mab_sco_repack` 可执行（`chmod +x`），无 Wine 依赖 | `Logs/linux-smoke.log` |
| SCO 样本 roundtrip | **通过**：`unpack → repack → unpack` 后 `mission_objects.json`、AI mesh、`layer_turf.pgm`、`layer_ground_elevation.pfm` 一致；重打包 SCO 与 Windows 基线**逐字节相同** | `Logs/linux-smoke.log` |
| ms_converter 原生工具 | **通过**：20 个 converter 在合成 `Module_system` 上全部 `success`（total 20 / success 20 / skipped 0 / errors 0） | `Logs/linux-smoke.log` |
| ms_converter 基线对照 | **通过**：20 个输出 JSON 与 Windows 基线深度比较一致（唯一可解释差异：`flora_full.json` 的 `flags.raw_hex` 去掉 Python 2 `long` 后缀 `L`，该字段未被 C# 读取） | `scripts/linux/compare_ms_json.py` 输出 |
| C# 调用侧 | **通过**：`ScoHelpers`、`MBSCOHelpers`、`MBSceneDataManager`、`ExportTab`、`MBModuleImportWizard`、`BrfSyncExecutor` 均走迭代 1 的 `MBToolResolver` / `MBProcessRunner`；Windows 分支保持原路径/参数 | `MBLinuxToolsTests`、现有代码路径 |
| 批处理编译 | **通过**：Unity 6000.6.12f1 退出码 0，日志无 `error CS` / `Scripts have compiler errors` | `Logs/linux-compile.log` |
| EditMode 测试 | **通过 46/46**（原 42 + 新增 4）：`failed="0"`、`passed="46"`、`result="Passed"` | `TestResults/editmode.xml`、`Logs/linux-tests.log` |
| 复现命令 | `bash scripts/linux/verify.sh` 退出码 0，输出 `[verify] PASS: smoke OK, compile 0 errors, EditMode tests failed="0"` | — |

---

## 2. 交付工具、源码来源与许可证

工具目录：`Assets/MBEditor/ExternalTools/linux/`（原 Windows `.exe` 未删除、未改动）。

| Linux 工具 | 源码来源 | 许可证 | 说明 |
|---|---|---|---|
| `mab_sco_unpack` | <https://github.com/Swyter/mab-tools>（`mab_sco_unpack.py`，commit `eca28d9`） | **Unlicense**（public domain，文本见 `MabScoTools-UNLICENSE.txt`） | Python 3 源码；增加 UTF-8 输出、接受 `-o` 与历史位置参数两种形态、OSError 顶层返回非零退出码 |
| `mab_sco_repack` | 同上（`mab_sco_repack.py`） | **Unlicense** | Python 3 源码；增加 UTF-8 输出、删除未使用硬编码 Windows 路径、OSError 顶层返回非零退出码 |
| `ms_converter` | **从仓库内 `Converters/ms_converter.exe`（PyInstaller 3.6 / Python 2.7）恢复**：20 个 `convert_*.py` 以明文源码存于 CArchive（entry type `x`），入口 `ms_converter.pyc` 反编译确认 CLI 后以 Python 3 重写 | 上游仓库随工程分发的内置工具，仓库内无独立 converter 许可证文件 | Python 3 CLI；支持 `--list --json`、`--all`、`--converter/--source/--output/--filename/--quiet/--json`，退出码与 `cli_api.md` 一致 |
| `ms_converters/convert_*.py` | 上述 exe 内嵌的 20 个明文脚本 | 同上 | `lib2to3` 机械转换 + 修正 `ensure_unicode_recursive` 的 bytes/str 分支；转换逻辑与字段不变 |

来源与移植细节见 `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md`。

### 2.1 CLI 与 C# 调用形态对齐

- SCO 解包：`ScoHelpers.ExtractSco` 使用 `<sco> -o <dir>`；`MBSCOHelpers.Unpack` 历史上传入 `<sco> <dir>`（原 Windows exe 只接受 `-o`，该形态在 Windows 上原本会失败）。Linux `mab_sco_unpack` **两种形态都接受**，并在 smoke/EditMode 中分别覆盖。
- SCO 重打包：`MBSCOHelpers.Repack` → `<dir> -o <sco> -mo repack -ai repack -te repack`，与上游脚本参数一致。
- ms_converter：`MBModuleImportWizard.ExecuteJsonConversion` 传 `--converter <name> --source <dir> --filename <file> --output <dir> --quiet`；`BrfSyncExecutor.SyncJsonData` 传 `--converter <name> --source <dir> --output <dir> --quiet`；均保留 60s 超时与 `MBProcessRunner` 错误呈现。
- 工具路径由 `MBToolResolver` 解析到 `ExternalTools/linux/<tool>` 并校验可执行位；运行由 `MBProcessRunner` 统一执行（`ArgumentList`、UTF-8、超时）。Windows 仍解析到原 `.exe` 路径，调用语义未改。

---

## 3. Windows 基线对照方法与结果

本机无 Windows，使用 Wine 运行原 Windows 工具生成基线；**Wine 仅用于开发期生成基线，不是产品运行时依赖**。

### 3.1 基线生成

- Wine：`/opt/deepin-wine11-stable/bin/wine`（Wine 11.0）。
- PyInstaller 自解压兼容处理：Wine 下 `ms_converter.exe` / `mab_sco_*.exe` 创建 `_MEI*` 临时目录时权限被写成 `0000`，导致自解压失败；基线生成时使用仅本地生效的 `LD_PRELOAD` 小垫片把 `mkdir(..., 0)` 改为 `0700`，并设置 `PYTHONIOENCODING=utf-8` 避免 GBK 控制台编码错误。垫片不入库、不属于交付物。
- 合成样本：`tests/linux/fixtures/Module_system`（44 个最小 `.py`，覆盖 20 类数据）与 `tests/linux/fixtures/scn_synthetic.sco`（2 个 mission object、三角形 AI mesh、2×2 地形两层）。
- 基线输出保存在 `tests/linux/fixtures/ms_converter_baseline/`（20 个 JSON）与 `tests/linux/fixtures/sco_baseline/`。

### 3.2 对比结果

- **ms_converter**：Windows `--all --json --quiet` 结果 20/20 success；Linux 原生结果同样 20/20 success，`converter/status/source_module/output_file/count` 元数据逐项一致。20 个输出 JSON 深度比较一致：
  - 唯一数值差异：`flora_full.json` 的 `flags.raw_hex` 在 Python 2 为 `0x...L`（`hex(long)` 后缀），Python 3 为 `0x...`（无 `L`）。`MBFloraJsonDecoder` 只读取 `raw_value`/`density`/类型与地形标志，不读取 `raw_hex`，因此不影响导入。
  - JSON 键顺序因 Python 2 字典散列与 Python 3 插入顺序不同而不同；按解析后的结构比较完全一致。
  - 行尾：Windows 基线文本为 CRLF，Linux 为 LF；比较时按解析结果比较。
- **SCO**：
  - Windows exe 解包输出统一 CRLF 后与 Linux 解包输出逐字节一致（`ai_mesh.obj` 前两行含生成时间戳，比较时跳过）。
  - Linux 重打包生成的 `.sco` 与 Windows exe 重打包输出**逐字节一致**（657 bytes）。
  - Linux `unpack → repack → unpack` 关键数据（mission objects JSON、PGM、PFM、AI mesh）一致。

### 3.3 可解释的行为差异（相对 Windows exe）

1. `flora_full.json` `raw_hex` 无 Python 2 `long` 后缀 `L`（见上，C# 未使用）。
2. 输出文本换行为 LF（Linux 原生），JSON 语义相同。
3. 错误路径改进：SCO 工具文件打开失败返回非零退出码；`ms_converter` 不再向源 Module_system 临时复制/删除 converter 脚本、不写 `__pycache__`，单个 converter 出错不会中断 `--all`。
4. `mab_sco_unpack` 额外兼容 C# 历史位置参数形态（Windows exe 不接受该形态）。

---

## 4. 新增测试与 smoke

### 4.1 CLI smoke：`scripts/linux/smoke_tools.sh`

由 `scripts/linux/verify.sh` 作为 Step 1/3 自动执行，日志 `Logs/linux-smoke.log`：

1. 检查 3 个 Linux 工具存在且具备可执行位；
2. SCO：`-o` 与位置参数两种解包、与 Windows 基线 `sco_baseline/` 比较、repack 后与 Windows 基线 SCO 字节比较、`unpack→repack→unpack` 轮转比较、缺失输入返回非零；
3. ms_converter：`--list --json` 校验 20 个名称；复制 fixture 到临时目录运行 `--all`，校验 20/20 success，用 `scripts/linux/compare_ms_json.py` 与 Windows 基线 JSON 深度比较；校验源目录未被修改；验证单 converter + `--filename`。

### 4.2 EditMode 新增用例（`Assets/MBEditor/Tests/EditMode/MBLinuxToolsTests.cs`，4 项）

| 用例 | 覆盖 |
|---|---|
| `NativeLinuxTools_AreResolvedAndExecutable` | `MBToolResolver` 解析 Linux 工具为 Available、可执行；`MBProcessRunner` 使用解析路径启动成功 |
| `MsConverter_ListJson_ContainsEveryWizardConverterName` | CLI `--list --json` 包含 `MBDataJsonImporter.ConverterConfigs` 的全部 20 个 converter 名 |
| `MsConverter_ConvertsSyntheticModuleSystem_WithResolverAndRunner` | 通过 `MBProcessRunner` 运行 `--all`，生成 20 个 JSON，源目录无残留 |
| `ScoTools_UnpackRepackRoundtrip_WithResolverAndRunner` | 通过 `MBSCOHelpers.Unpack`（位置参数）、`ScoHelpers.ExtractSco`（`-o`）、`MBSCOHelpers.Repack` 完成解包/重打包/再解包并比较关键数据 |

### 4.3 验证命令与预期输出

```bash
bash scripts/linux/verify.sh
```

```
[verify] Step 1/3: Linux tool smoke (Logs/linux-smoke.log)
[verify] Smoke OK
[verify] Step 2/3: batchmode compile (Logs/linux-compile.log)
[verify] Compile OK
[verify] Step 3/3: EditMode tests (Logs/linux-tests.log, TestResults/editmode.xml)
[verify] PASS: smoke OK, compile 0 errors, EditMode tests failed="0"
[verify] Logs: Logs/linux-smoke.log Logs/linux-compile.log Logs/linux-tests.log
[verify] Results: TestResults/editmode.xml
```

实际结果：`TestResults/editmode.xml` 根节点 `total="46" passed="46" failed="0" result="Passed"`。

---

## 5. 剩余风险与后续事项

1. **真实模块样本未验证**：`Module_system` fixture 为合成最小样本；真实 Native/Mod 的 `header_*.py`/`module_*.py` 若含 Python 2 专属语法（如 `print` 语句、`iteritems`）在 Python 3 下导入会失败。建议后续用用户本地合法模块样本做一次 `--all` 实跑；必要时在 CLI 加载前做 2to3 预处理或提供兼容开关。
2. **converter 来源为 exe 恢复**：`ms_converter.exe` 的 20 个脚本已按明文恢复并校验；但仓库内没有 converter 上游仓库/独立许可证文本。如上游作者提供正式源码仓库，可后续替换/对齐。
3. **Windows 回归未在真 Windows 上运行**：本机无 Windows；Windows 路径与参数未改，基线由 Wine 运行原 exe 生成。发布前仍建议在 Windows Unity 上跑一次既有流程。
4. **GUI 手工确认**：`MBToolset/Diagnostics/Linux Preflight` 现在应显示 `ms_converter`、`mab_sco_unpack`、`mab_sco_repack` 为 **Available**（其余 `texconv`、`brf_sync`、`TerrainGenerator` 仍为 Missing），可在桌面 Unity 中确认。
