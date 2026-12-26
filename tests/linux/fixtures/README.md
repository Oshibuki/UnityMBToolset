# Linux 兼容测试 fixture 说明

本目录全部内容为**合成最小样本**，不含任何受版权保护的游戏资源：

- `Module_system/`：44 个最小 `.py` 文件（header/ID 常量与 20 类模块数据），用于 `ms_converter` 的 CLI smoke、基线对比与 EditMode 测试。
- `scn_synthetic.sco`：按 SCO v4 格式构造的合成场景（2 个 mission object、三角形 AI mesh、2×2 地形含 turf 与 ground_elevation 两层）。
- `sco_baseline/`：在 Wine 中运行原 Windows `mab_sco_unpack.exe / mab_sco_repack.exe` 对上述合成 SCO 得到的基线输出（文本文件已统一为 LF，`ai_mesh.obj` 第 1-2 行含生成时间戳，比较时跳过）。
- `ms_converter_baseline/`：在 Wine 中运行原 Windows `ms_converter.exe --all` 对上述 `Module_system/` 得到的 20 个 JSON 基线文件。

基线生成说明（仅用于开发期对照，Wine 不是产品运行时依赖）：

1. `ms_converter.exe` / `mab_sco_*.exe` 为 PyInstaller 自解压程序；在 Wine 11 下直接运行会因 `_MEI*` 临时目录权限被建成 `0000` 而失败。基线生成时使用了一个仅本地生效的 `LD_PRELOAD` 小垫片，把 `mkdir(..., 0)` 改为 `0700`；同时设置 `PYTHONIOENCODING=utf-8` 以避免 GBK 控制台编码问题。该垫片不入库、不属于交付工具。
2. 生成命令：
   ```bash
   WINEPREFIX=<prefix> LD_PRELOAD=<shim> wine ms_converter.exe --all \
     --source 'Z:\\...\\Module_system' --output 'Z:\\...\\out' --json --quiet
   LD_PRELOAD=<shim> PYTHONIOENCODING=utf-8 wine mab_sco_unpack.exe sample.sco -o unpacked
   LD_PRELOAD=<shim> PYTHONIOENCODING=utf-8 wine mab_sco_repack.exe unpacked \
     -o repacked.sco -mo repack -ai repack -te repack
   ```
