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

### Iteration 3 新增 fixture（UMB-L12 / UMB-L13）

- `dds/inputs/`：6 个合成 DDS（`mip_bc1.dds` 16×16 DXT1 单 mip，`mip2_bc3.dds` 16×16 DXT5
  含 alpha 与 2 个 mip，`dim6x5_bc1.dds` 6×5 DXT1，`convert_bc1.dds`/`convert_bc2.dds`/`normal_bc3.dds`
  为 8×8 DXT1/DXT3/DXT5）。全部由 `scripts/linux/gen_dds_fixtures.py` 以确定性数学渐变生成，
  不含游戏资源。
- `dds/baseline/`：Wine 11 下用原 `texconv.exe` 对上述输入按 C# 调用参数生成的基线：
  `mip_bc1`/`mip2_bc3`（`-m 5 -keepcoverage 1.0 -y -o ...`）、
  `dim6x5_bc1`（`-w 8 -h 8 -keepcoverage 1.0 -y -o ...`）、
  `convert_bc1`/`convert_bc2`/`normal_bc3`（`<input> -ft png -srgb -y -o ... -nologo`）。
- `brf/source/`：合成 BRF 源目录（data.json + 1 个网格 OBJ、2 骨骼 SMD/动画 SMD、
  manifold 盒碰撞 OBJ、sphere 碰撞 OBJ），全部为手工构造的最小数据。
- `brf/baseline/`：Wine 11 下用原 `brf_sync.exe` 生成的基线：
  `imported/synthetic.brf`（source import）、`info/data.json`、`export/`（data.json 与
  OBJ/SMD）、`reimport/synthetic.brf`（export→import）。
- 基线生成命令示例（仅开发期对照；Wine 不是交付工具依赖）：
  ```bash
  WINE=/opt/deepin-wine11-stable/bin/wine
  TEX=Assets/MBEditor/ExternalTools/texconv.exe
  BRF=Assets/MBEditor/ExternalTools/BrfSync/brf_sync.exe
  "$WINE" "$TEX" -m 5 -keepcoverage 1.0 -y -o 'Z:\...\out\mip_bc1' 'Z:\...\mip_bc1.dds'
  "$WINE" "$TEX" 'Z:\...\normal_bc3.dds' -ft png -srgb -y -o 'Z:\...\out\normal_bc3' -nologo
  "$WINE" "$BRF" import   'Z:\...\brf/source' 'Z:\...\imported\synthetic.brf'
  "$WINE" "$BRF" info     'Z:\...\imported\synthetic.brf' 'Z:\...\info'
  "$WINE" "$BRF" export   'Z:\...\imported\synthetic.brf' 'Z:\...\export'
  "$WINE" "$BRF" import   'Z:\...\export' 'Z:\...\reimport\synthetic.brf'
  ```
- 注意：Wine 的 windowscodecs 把 WIC Fant 等非 NearestNeighbor 模式回退为最近邻，因此
  `texconv.exe` 在 Wine 下的重采样/生成 mipmap 基线表现为最近邻采样；Linux 工具默认模式
  复刻了该基线（详见 `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md`）。基线 JSON 中
  manifold 碰撞体的 `flags` 来自上游未初始化字段，比较脚本会归一化为 0。

### Iteration 4 新增 fixture（UMB-L14）

- `terraingen/flora_db.json`：手写的最小合成 flora 数据库（`flora_oak` tree + `flora_grass`
  grass，仅使用合成 mesh/id/密度值）。
- `terraingen/baseline_r3/`：Wine 11 下用原 `TerrainGenerator.exe` 对合成 region 3 hash
  `0x00000000364c8a1e80014050000060680001093200003039`、参数
  `--flora --flora-json --flora-db <flora_db.json>` 生成的基线输出（文本已统一为 LF）：
  `heightmap.txt`、`normals.txt`、`layers_info.txt`、`region_config.txt`、
  `tlt_{rock,earth,green,riverbed}.txt`、`flora.json`。
- 基线生成命令示例（仅开发期对照，Wine 不是交付工具依赖）：
  ```bash
  WINE=/opt/deepin-wine11-stable/bin/wine
  TG=Assets/MBEditor/ExternalTools/TerrainGenerator/TerrainGenerator.exe
  "$WINE" "$TG" 'Z:\\...\baseline_r3' \
    0x00000000364c8a1e80014050000060680001093200003039 \
    --flora --flora-json --flora-db 'Z:\\...\flora_db.json'
  ```
- 说明：原 `TerrainGenerator.exe` 不生成 `mesh.txt`（基线文件集中无该文件），Linux 原生实现
  按原行为不输出该文件。基线版本在合成案例上的数值容差见
  `scripts/linux/compare_terraingen.py` 与 `docs/linux/iteration-4-verification.md`。

### 真实 Mod 回归补充 fixture（未压缩 DDS / 地形容差）

- `dds/inputs/uncompressed_bgra8.dds`：8×8 B8G8R8A8 未压缩 DDS（纯数学渐变 + 变化 alpha）；
  `dds/inputs/uncompressed_l16.dds`：8×8 L16（R16_UNORM）16 位未压缩 DDS，含 4 级 mip。
- `dds/baseline/uncompressed_bgra8/`：Wine 原 `texconv.exe` 对
  `uncompressed_bgra8.dds -m 4 -keepcoverage 1.0` 的基线；
  `dds/baseline/convert_bgra8/`：同输入的 `-ft png -srgb` PNG 基线（比较像素）；
  `dds/baseline/convert_l16/`：`uncompressed_l16.dds -f B8G8R8A8_UNORM` 的基线。
  这些 fixture 同时覆盖 `texconv` 的未压缩格式 mip 修复（BGRA8 最近邻）、PNG 输出与
  L16→BGRA8 转换，以及 `DDSPostprocessor` 的旧式 DDS 识别/转换。
- 地形容差：`scripts/linux/compare_terraingen.py` 对 `heightmap.txt` 与 `normals.txt`/
  `tlt_*.txt` 一样使用相对容差 `2e-5`；`smoke_tools.sh` 会用临时修改的基线自检
  “容差内通过 / 超容差失败”。

### Iteration 5 新增 fixture（UMB-L15）

- `module_e2e/module.ini`：合成自定义模块的 `module.ini`（仅合成字段，无游戏资源）。
  E2E 测试与 `scripts/linux/prepare-synthetic-module.sh` 在临时目录中把它与已有合成样本
  组装成最小 Warband 模块布局：
  - `Module_system/` 复用 `tests/linux/fixtures/Module_system/`（44 个最小 `.py`）；
  - `Resource/synthetic.brf` 复用 `brf/baseline/imported/synthetic.brf`（合成 BRF）；
  - `Textures/tex_diffuse.dds`、`tex_normal.dds` 复用 `dds/inputs/convert_bc1.dds`、
    `dds/inputs/normal_bc3.dds`（合成 DDS，无第三方纹理）；
  - 场景/地形阶段复用 `scn_synthetic.sco`、`terraingen/flora_db.json` 与
    `terraingen/baseline_r3/` 的合成数据。
  该布局全部由仓库内合成样本在运行时/脚本中复制组装，不提交任何游戏资源。
