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

## texconv（UMB-L13）

- 上游来源：<https://github.com/microsoft/DirectXTex>（**MIT**）
  - 固定提交 `9260384a375e0b39e7b22c8c67fd0d060f0c948a`（tag `oct2024`，对应仓库内
    `texconv.exe` 的 FileVersion `2024.10.29.1`）；
  - Linux 库依赖：`microsoft/DirectXMath` commit
    `d9639569f69b0c3557ccfeeccca0c84f251555ab`（MIT）、
    `microsoft/DirectX-Headers` commit
    `364a2f4446b845e2046b3121a5d315e9e4e12f78`（MIT）、
    `sal.h`（.NET Foundation，MIT；vendored 于 `native/texconv/third_party/sal.h`）。
  - 许可证文本：同目录 `DirectXTex-LICENSE.txt`、`DirectXMath-LICENSE.txt`、
    `DirectX-Headers-LICENSE.txt`。
- 实现方式：上游 CMake 的 `texconv` 命令行目标受 `WIN32` 条件限制且依赖 WIC/Win32 API，
  但 DirectXTex 库本身可在 Linux 构建。本目录交付的 Linux 原生 `texconv` 由
  `native/texconv/main.cpp`（约 500 行 CLI）链接 Linux 构建的 `libDirectXTex.a` 组成，
  实现 C# 调用点用到的选项子集：`-w`、`-h`、`-m`、`-keepcoverage`、`-ft png`、
  `-srgb`、`-y`、`-o`、`-nologo`。内部处理顺序与上游 `Texconv/texconv.cpp` 一致：
  DDS 读取 → BC 解压 → 重采样/生成 mipmap → keepcoverage → BC 压缩 → 写出 DDS/PNG。
- 构建：`bash scripts/linux/build_texconv.sh` 在临时目录拉取上述 pinned commit，
  用 cmake/g++ 构建库并静态链接 libpng/zlib；运行时仅依赖 libc/libm/libstdc++/libgcc_s。
- 默认重采样过滤行为与 Wine 基线说明：Windows texconv 在未指定 `-if` 时把默认过滤交给 WIC
  （`WICBitmapInterpolationModeFant`）。本机无 Windows，基线由 Wine 11 运行原
  `texconv.exe` 生成；Wine 的 windowscodecs 位图缩放器仅实现 NearestNeighbor，其余模式
  （含 Fant）回退为最近邻，采样规则为整数左上采样 `src = (dst * srcSize) / dstSize`。
  `native/texconv/main.cpp` 在默认过滤模式下复刻该映射，因此 DDS 输出与提交的基线逐字节一致。
  若改在真实 Windows 上以 WIC Fant 运行 texconv，重采样/生成 mipmap 的像素可能与 Wine 基线
  不同（尺寸、格式、mip 布局不变）；DDS→PNG 不经过重采样，与 WIC 过滤无关。
- 基线对照（合成 fixture，见 `tests/linux/fixtures/README.md`）：
  - mipmap 修复（16×16 BC1/BC3，`-m 5 -keepcoverage 1.0`）：16×16、5 mips、格式不变，
    解码像素逐像素一致，输出 `.dds` 与 Windows 基线**逐字节一致**；
  - 尺寸修复（6×5 BC1 → 8×8，`-w 8 -h 8 -keepcoverage 1.0`）：输出 8×8、4 mips，
    与 Windows 基线**逐字节一致**；
  - DDS→PNG（BC1/BC2/BC3，`-ft png -srgb`）：RGBA8 8×8，解码像素逐像素一致
    （maxdiff = 0）；PNG 容器字节不同（libpng 与 WIC 编码器差异），不影响像素/通道/尺寸比较。

## brf_sync（UMB-L12）

- 上游源码：<https://github.com/markpryk/brf_sync_tools>，固定提交
  `19753d690498c2aa5c900f1d9ba682aac146457e`（`--version` 输出
  `BRF Synchronizer v2.0 (standalone, Qt-free)`，与仓库内 `brf_sync.exe` 一致；后续
  567fd41 仅把版本字符串改为 v0.8，其余源码相同）。该仓库即 `BRF_SYNC.md` 描述的
  OpenBRF 衍生 Qt-free 公开源码（/tmp 拉取日期 2026-12-26）。
- 许可证：`brf_sync` 仓库 `LICENSE` 与 README 声明 **GPL-2.0**；内置依赖：
  - `dependencies/vcglib/`：VCGLib（`LICENSE.txt` 为 GPLv3 文本；所用头文件标注
    GPL v2-or-later；`eigenlib/` 为 Eigen，MPL2）；
  - `dependencies/nlohmann/json.hpp`：nlohmann/json（MIT，许可证头见文件首部）。
  - 许可证文本随完整源码保存在 `native/brf_sync/`（`LICENSE`、
    `dependencies/vcglib/LICENSE.txt` 等），并在 Linux 工具旁放置
    `BrfSync-GPL-2.0.txt`。**注意**：GPL-2.0-only 与 vcglib 的 GPL-3.0 文本之间的兼容性
    属于上游既有问题，正式再分发前建议法务确认。
- 源码与构建：上游源码完整 vendored 至 `native/brf_sync/`（保留上游
  `CMakeLists.txt`/`README.md`/`LICENSE`；将 vcglib/eigen 依赖裁剪为编译所需头文件闭包
  207 个文件）。`bash scripts/linux/build_brf_sync.sh` 用 cmake + g++ Release 构建并安装到
  `Assets/MBEditor/ExternalTools/linux/brf_sync`；不依赖 Qt、不访问网络；运行时仅依赖
  libstdc++/libm/libgcc_s/libc。
- 本地最小补丁（`brfBody.h` +1 行、`brfBody.cpp` +6 行）：为 `BrfBodyPart` 增加默认构造
  函数，初始化 `type/ori/center/radius/dir/flags`。原因：上游在读取 manifold 碰撞体时不给
  `flags` 赋值，导致 data.json 的 `primitives[*].flags` 输出未初始化内存垃圾（同一 Windows
  基线多次运行分别得到 4263801960 / 4263802184 / 4263798792）。Linux 构建将 manifold flags
  确定性置 0；manifold 的 flags 不写入 BRF 二进制，因此导入产物字节流仍与 Windows 基线一致。
- 基线对照（合成 fixture）：
  - `import`（source folder → BRF）：`synthetic.brf` 与 Windows 基线**逐字节一致**；
  - `info`：data.json 语义一致（仅 CRLF→LF 换行差异；manifold primitive.flags 在基线中为
    未定义值，比较脚本对该字段按 0 归一化）；
  - `export`：data.json 语义一致；Meshes/Skeletons/Animations/Collisions 文件统一换行后
    逐字节一致；导出目录再次 `import` 的 BRF 与 Windows 基线**逐字节一致**；
  - CLI smoke 与 EditMode 测试均不调用 Wine。
