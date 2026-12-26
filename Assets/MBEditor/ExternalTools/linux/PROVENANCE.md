# Linux 原生外置工具来源与许可证

本目录是迭代 2（UMB-L10 / UMB-L11）交付的 Linux 原生 Python 3 工具，供
`MBToolResolver` 解析到 `Assets/MBEditor/ExternalTools/linux/<tool>` 后由
`MBProcessRunner` 直接执行。Windows 原有的 `.exe` 保持不变，Wine 不是运行时依赖。

## mab_sco_unpack / mab_sco_repack（UMB-L10）

- 上游来源：<https://github.com/Swyter/mab-tools>（commit `eca28d9bdbb9a42281e99cb6d6eb84c1935034d4`，2026-12-26 拉取）
- 原始文件：`mab_sco_unpack.py`、`mab_sco_repack.py`
- 许可证：**Unlicense**（public domain dedication），完整文本见同目录 `MabScoTools-UNLICENSE.txt`
- 本地适配（仅最小改动，核心逻辑与上游一致）：
  1. 增加 Python 3 shebang 与 UTF-8 输出流重配置，避免非 UTF-8 locale 下打印 `«»` 失败；
  2. `mab_sco_unpack` 额外接受 C# `MBSCOHelpers.Unpack` 历史使用的第二个位置参数作为输出目录（等价于 `-o`），同时保持 `-o` 形态；
  3. 文件系统 OSError 顶层处理返回非零退出码，便于 `MBProcessRunner` 呈现错误；
  4. `mab_sco_repack` 删除未使用的硬编码 Windows 示例路径变量（不改变行为）。
- 与 Windows `mab_sco_*.exe` 对照：在合成样本上生成的重打包 SCO 与 Wine 运行的 Windows exe 输出**逐字节一致**；解包产物在统一换行后一致。

## ms_converter 与 ms_converters/（UMB-L11）

- 源码来源：**从仓库内 `Assets/MBEditor/ExternalTools/Converters/ms_converter.exe` 恢复**
  - 该 exe 为 PyInstaller 3.6 打包的 Python 2.7 程序。
  - 20 个 `convert_*.py` 以明文源码形式存放在 PyInstaller CArchive 中（entry type `x`），已原样提取；
  - 入口 `ms_converter.pyc` 为 Python 2.7 字节码，使用 uncompyle6 反编译以确认 CLI 行为与结果 JSON 字段，再用 Python 3 重写为 `ms_converter`。
- 许可证/授权：`ms_converter.exe` 由 UnityMBToolset 上游仓库随工程一并分发，仓库内未附带独立的 converter 许可证文件；本目录内容是该仓库内置工具的源码恢复与 Python 3 适配，未从外部引入第三方代码。如上游作者另有许可证声明，以该声明为准。
- Python 2 → 3 移植方式：对 20 个脚本执行 `lib2to3` 机械转换并修正 `ensure_unicode_recursive` 的字节/字符串分支（Python 3 中 `str` 不再有 `.decode()`）；转换逻辑、字段与排序保持原样。
- CLI 兼容性：
  - 支持 `--list/-l [--json]`、`--converter/-c`、`--all/-a`、`--source/-s`、`--output/-o`、`--filename/-f`、`--json`、`--quiet/-q`，退出码与 `docs/cli_api.md` 一致；
  - 与 Windows 基线对照：合成 Module_system 上 20/20 converter 成功，输出 JSON 深度比较一致（唯一已知差异：`flora_full.json` 的 `flags.raw_hex` 在 Python 2 中带 long 后缀 `L`，Python 3 不带；该字段未被 C# `MBFloraJsonDecoder` 读取）；
  - 改进：不再向用户 Module_system 目录临时复制/删除 converter 脚本；单个 converter 失败不会中断 `--all`。
