# 真实 Mod 回归报告（Steam Warband / Native，Phase 1 资产 + Phase 2 数据转换）

> 环境：Deepin 25（Linux x86_64），Unity 6000.6.12f1，Wine 11（仅开发期基线对照）。
> 游戏目录：`/home/chjlxxc/.local/share/Steam/steamapps/common/MountBlade Warband`
> **只读使用**；未将任何游戏资源复制进仓库或提交；派生数据写入被忽略的
> `Logs/real-mod-regression/`，回归后已清理游戏衍生副本，仅保留统计/日志/JSON 报告。
> Phase 2 另从 TaleWorlds 官方下载 Warband Module System 1.171 到被忽略的
> `Logs/real-mod-regression/module_system_1171/` 本地只读使用，同样未入库（见第 4 节来源/许可）。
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
| 整个 `Modules/` | **没有任何真实 `module_*.py` / `Module_system`**（Steam 只安装编译后的 `.txt` 数据）；Phase 1 无法直接对真实模块执行 `ms_converter`；Phase 2 已另行合法下载官方 Module System 1.171 作为数据源（见第 4 节） |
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

## 4. Phase 2：真实 Module System 1.171 数据转换与完整导入

执行链路：`ConfigurePaths → ConvertToJson（ms_converter 处理真实 .py）→ CreateScriptableObjects → CreateModelData/AssignMaterials/TerrainPalette → CreateModels → CreatePrefabs`。

### 4.1 官方来源、版本与许可记录

| 项目 | 内容 |
|---|---|
| 来源页 | <https://www.taleworlds.com/en/Games/Warband/Download> |
| 下载 URL | <http://download.taleworlds.com/mb_warband_module_system_1171.zip> |
| 下载日期 | 2026-12-27 |
| 文件/大小 | `mb_warband_module_system_1171.zip`，1,387,976 字节 |
| SHA-256 | `b8d5095031ed2b9df0a4020097bea06b6137022a52cd24a9d5c6b575444b16e1` |
| 内容结构 | 129 个归档项 / 127 个文件：顶层 `Module_system 1.171/`（115 个 `.py`，含 `header_*`/`ID_*`/`module_*`/`process_*`）与 `Module_data 1.171/`（3 个 `.py`：`Flora_kinds.py`、`Ground_specs.py`、`Skyboxes.py`，另有 `.txt`/`.h`）；源码时间戳 2010–2016 |
| 许可 | 压缩包内**没有 LICENSE/EULA/COPYING 文本**，仅 `Module_system 1.171/Readme.txt` 指向 `www.taleworlds.com/mb_module_system.html`。本次仅作本地只读测试源使用，不提交、不分发；再分发/授权合规仍由用户决定 |
| 本地位置 | 仅存于 Git 忽略目录 `Logs/real-mod-regression/module_system_1171/`（zip 与只读解压副本），未修改 Steam 游戏目录 |

### 4.2 Python 2 源码兼容诊断与修复

首次直接用 Linux `ms_converter --all` 处理真实源码：**16/20 成功，4 个失败**（均因官方 1.171 源码为 Python 2）：

| Converter | 源文件 | 初始失败原因 |
|---|---|---|
| flora | `Flora_kinds.py:184` | Python 2 `print "Exporting flora data..."`；另有 `xrange` |
| ground_specs | `Ground_specs.py:58` | Python 2 `print ...`；`save_python_header()` 内使用 `xrange` |
| skyboxes | `Skyboxes.py:76` | Python 2 `print "Exporting skyboxes..."` |
| troops | `header_troops.py:260`（由 `module_troops.py` 导入） | Python 2 `print "Error with upgrade def: ..."` |

- 对全部 118 个真实 `.py` 做 Python 3 语法扫描：35 个解析失败，其中转换器加载链仅上述 4 个；其余为 `process_*.py` 打包构建脚本（`ms_converter` 不执行；其中 2 个有 tab/空格混用）。如用户要直接用 Python 3 运行官方 `process_*.py`，仍需 Python 2 或另行兼容化（选项：用 Python 2 运行；或对脚本单独 2to3 + 缩进修正）。
- 修复全部位于本项目职责内的 Linux 工具层，**不改动官方源文件**：
  1. 新增 `Assets/MBEditor/ExternalTools/linux/ms_converters/_py2compat.py`：仅当 Python 3 解析失败时用内存中的纯标准库（`tokenize`）`print` 语句翻译器翻译 Python 2 `print` 语法（语义对齐 `lib2to3.fixes.fix_print`，TabError 时 expandtabs 重试；不依赖 Python 3.13 已移除的 `lib2to3`，Python 3.12/3.13+ 均可用）；为源模块注入 Python 2 内建兼容名（`xrange`/`long`/`unicode`/`basestring`/`raw_input`/`unichr`/`reduce`/`cmp`/`execfile`/`file`），并按模块提供独立 builtins，避免污染转换器自身；
  2. `ms_converter` 预加载改用兼容加载器，并在运行转换器期间安装 `sys.meta_path` 源目录导入钩子，覆盖 `header_*`/`module_*`/`ID_*` 传递导入；预加载时重定向 stdout，防止源码顶层 `print` 污染 `--json` 输出；
  3. `convert_skyboxes.py` 优先复用兼容预加载模块并保留兼容 exec 回退；`convert_ground_specs.py` 的 exec 回退使用同一兼容加载器；
  4. 转换过程仍屏蔽源码写文件操作（`open` 写返回 dummy），且 `sys.dont_write_bytecode=True`；运行前后官方源码树大小/mtime 哈希一致、无 `__pycache__`/`*_full.json` 残留。
- 修复后 Linux 原生 `ms_converter` 对真实 Module System 1.171：**20/20 成功**（合并目录 CLI 与向导使用的分目录调用均 20/20），`--json` 输出为干净 JSON。
- **Python 3.13+ 兼容（CI 托管 runner 修复）**：GitHub Actions `ubuntu-latest`（ubuntu-26.04）使用 Python 3.14，`lib2to3` 已在 Python 3.13 移除，原 `_py2compat.py` 会因 `ModuleNotFoundError: No module named 'lib2to3'` 导致 4 个 Python 2 源转换器失败。`_py2compat.py` 改为纯标准库 `tokenize` 实现 Python 2 `print` 语句翻译（语义对齐 `lib2to3.fixes.fix_print`：`print`、`print a, b`、尾逗号 `end=" "`、`print >>f, ...`、`print (a, b)` 元组；`print (x)`/`print()` 保持不变），不依赖 `lib2to3`。在 Python 3.12.13 与 3.13.18 下分别验证：合成 fixture 20/20 且 JSON 与 Windows 基线一致；真实 Module System 1.171 `--all` 与向导逐文件调用均 20/20；两版本输出逐字节一致；与旧 `lib2to3` 实现的真实源码输出逐字节一致；`check_release.py` 13 项与 `smoke_tools.sh` 全绿；源目录无 `__pycache__`/`*_full.json` 残留。`check_release.py` 新增两条防回归检查（`_py2compat.py` 不得 import `lib2to3`、翻译器功能探针）。

### 4.3 20 个 converter 真实数据结果（官方 Module System 1.171）

测试源：`Logs/real-mod-regression/module_system_1171/extracted`（`ConfigurePaths` 递归找到 20/20 个必需源文件：17 个来自 `Module_system 1.171/`，3 个来自 `Module_data 1.171/`，`missing=[]`）。
Windows 基线：同一源码用 Wine 11 运行仓库内原 `ms_converter.exe`（20/20 成功），归一化 Python 2 `hex(long)` 尾缀 `L` 后深度比较。

| Converter | Source | Status | Count | Output | Entries | Bytes | Windows baseline |
|---|---|---|---|---|---|---|---|
| animations | module_animations.py | success | 670 | animations_full.json | 670 | 816,254 | 一致 |
| factions | module_factions.py | success | - | factions_full.json | 34 | 20,263 | 一致 |
| flora | Flora_kinds.py | success | - | flora_full.json | 82 | 97,917 | 一致 |
| ground_specs | Ground_specs.py | success | 11 | ground_specs_full.json | 11 | 6,993 | 一致 |
| items | module_items.py | success | - | items_full.json | 620 | 1,475,416 | 仅符号别名差 258 处 |
| map_icons | module_map_icons.py | success | 189 | map_icons_full.json | 189 | 38,571 | 一致 |
| meshes | module_meshes.py | success | 555 | meshes_full.json | 555 | 310,325 | 一致 |
| music | module_music.py | success | 74 | music_full.json | 74 | 78,401 | 一致 |
| particle_systems | module_particle_systems.py | success | - | particle_systems_full.json | 60 | 116,463 | 一致 |
| parties | module_parties.py | success | - | parties_full.json | 240 | 272,789 | 一致 |
| party_templates | module_party_templates.py | success | - | party_templates_full.json | 63 | 80,242 | 一致 |
| postfx | module_postfx.py | success | 9 | postfx_full.json | 9 | 8,489 | 一致 |
| scene_props | module_scene_props.py | success | - | scene_props_full.json | 1046 | 543,912 | 一致 |
| scenes | module_scenes.py | success | - | scenes_full.json | 554 | 295,657 | 一致 |
| skills | module_skills.py | success | 42 | skills_full.json | 42 | 26,087 | 一致 |
| skins | module_skins.py | success | - | skins_full.json | 2 | 17,971 | 一致 |
| skyboxes | Skyboxes.py | success | 14 | skyboxes_full.json | 14 | 16,146 | 一致 |
| sounds | module_sounds.py | success | 200 | sounds_full.json | 200 | 94,081 | 一致 |
| strings | module_strings.py | success | 3399 | strings_full.json | 3399 | 774,003 | 一致 |
| troops | module_troops.py | success | - | troops_full.json | 1072 | 1,747,628 | 一致 |
| **合计** | | **20/20 success** | | | **8936** | **6,837,608** | **19/20 一致；1 个已知符号别名差** |

- 说明：`Count` 为转换器 stdout 报告值；`Entries` 为输出 JSON 顶层条目数；`Bytes` 为输出文件大小；Windows 基线 20/20 成功且条目数相同。
- 归一化规则：Python 2 `hex(long)` 在所有 hex 字段（`raw_hex`、`hex`、`*_bits_only_hex`、`master_flags.hex` 等）会带尾缀 `L`，Python 3 不带；已更新 `scripts/linux/compare_ms_json.py` 统一归一化所有匹配 `^0x[0-9a-fA-F]+L$` 的字符串（仅为显示字段，C# 解码使用数值字段）。
- 唯一剩余差异：`items_full.json` 共 258 处叶子值为重复 bit 别名的符号名差异（`itc_pike`/`itc_greatlance` 48、`itp_doesnt_cover_hair`/`itp_can_penetrate_shield` 140、`itp_fit_to_head`/`itp_offset_lance` 53、`itp_covers_head`/`itp_couchable` 17）。原因：`convert_items.py` 从 `globals()` 构建反向表，Python 2 字典遍历顺序使重复 bit 别名的覆盖顺序与 Python 3 插入顺序不同；**底层数值 flags/raw_value 完全一致**，Unity `MBItemJsonDecoder`/Item flag 解码器读取数值位解码，不影响导入功能。未模仿 Python 2 字典哈希顺序以保持确定性，此差异记录为已知显示名差异。
- 详细机器可读结果：`Logs/real-mod-regression/unity/module-system-converters.json`（逐 converter 状态、耗时、count、entries、bytes、基线比较）。

### 4.4 Unity 完整导入链路（真实 Native + 官方 Module System 1.171）

通过新增入口 `MBRealModRegression.RunModuleSystemImportBatch`（无头 `-batchmode -nographics`）执行完整数据链路与模型/Prefab 生成：

- `ConfigurePaths`：`ModuleSystemPath` 指向官方解压根目录（包含 `Module_system 1.171/` 与 `Module_data 1.171/` 两个子目录）；向导递归匹配 20/20 个必需文件并记录各自目录，`missingModuleFiles=[]`，`configurePathsComplete=true`，`wizardFoundConverterCount=20`。
- `ConvertToJson`：Unity 日志逐个显示 `✓ SUCCESS: <converter> → <output>`，20/20 个 `*_full.json` 生成。

| Step | Name | 结果 | 说明 |
|---|---|---|---|
| ImportResources | Import Resources | OK | 220 BRF 导出（`core_physics_materials.brf` 仍为唯一失败，与原工具一致） |
| ImportTextures | Import Textures | OK | 733 DDS，未压缩格式转换正常，DDS `LogError` 0 |
| CreateMaterials | Create Materials | OK | 633 材质 |
| PopulateBrfData | Populate BRF Data | OK | 220 `MBBrfData` |
| ConvertToJson | Convert Module Data → JSON | OK | 20/20 converter 成功（真实 `.py`） |
| CreateScriptableObjects | Create ScriptableObjects | OK | 3,948 个 ScriptableObject `.asset`（`DataBase/Data` 树） |
| CreateModelData | Create BRF DataBase | OK | 220 BRF 聚合数据库 |
| AssignMaterials | Assign Materials | OK | `Already complete`（CreateModelData 后检查已满足） |
| CreateTerrainPalette | Create Terrain Palette | OK | 生成 `Native_TerrainPalette.asset` |
| CreateModels | Create Models | OK | 2,937 个模型 Prefab 创建（2,939 组，2 跳过；日志 `Model Prefabs: 2937 created, 2 skipped`） |
| CreatePrefabs | Create Prefabs | OK | 实体 Prefab：Items 605、SceneProps 1046、Flora 82（共 1,733）+ Particle 60（位于 `DataBase/ParticleSystems`）；Flora Library 构建成功 |

- 总耗时 **786.31s**；报告摘要：`jsonFileCount=20`、`scriptableObjectAssetCount=3948`、`entityPrefabCount=1733`、`modelPrefabCount=2937`、`brfFoldersWithDataJson=220`、`materialCount=633`、`meshObjCount=8011`、`brfAssetCount=220`、`logErrors=1`（仅非法 `core_physics_materials.brf`，与 Wine 原工具一致）、`logWarnings=1555`（既有 Unity FBX 无 normals 重算等导入警告为主）、`unsupportedDdsErrors=0`、`unityUnsupportedDdsErrors=0`、`passed=true`。
- 清理：回归结束自动删除派生 `Assets/MBModules/Native` 与相关 `.meta`，`Assets/MBModules` 目录清空移除，恢复 `MBEditorSettings.MbPath`；未写入 Steam 游戏目录。
- 报告：`Logs/real-mod-regression/unity/module-system-import.json`；完整日志：`Logs/real-mod-regression/unity/module-system-import.log`。

## 5. 真实场景链路（解包 / 地形 / Repack / Props 导出）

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

## 6. 真实高度图上的 Erosion / Tint Compute 数据级验证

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

## 7. 修复清单与新增测试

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
7. Phase 2 新增 `Assets/MBEditor/ExternalTools/linux/ms_converters/_py2compat.py`（及 `.meta`）：
   在不改写官方源码的前提下内存翻译真实 Python 2 `print` 语法、注入 Python 2 内建兼容名、
   提供源目录 meta_path 导入钩子与兼容 exec 加载器；`ms_converter` 预加载接入并抑制源码
   顶层 stdout 泄漏；`convert_skyboxes.py`/`convert_ground_specs.py` 复用/回退同一加载器。
8. Phase 2 更新 `MBRealModRegression`：新增 `RunModuleSystemImportBatch`，通过
   `UMB_REAL_MODULE_SYSTEM` 设置 `ModuleSystemPath` 并执行完整数据转换与模型/Prefab 链路，
   输出 `module-system-import.json` 后清理派生模块资产。
9. Phase 2 更新检查脚本：`compare_ms_json.py` 归一化所有 Python 2 hex long 的 `L` 尾缀；
   `check_release.py` 与 `setup-tools.sh` 检查 `_py2compat.py` 存在；
   `smoke_tools.sh` 显式断言 fixture 含 Python 2 `print` 探针并检查 `__pycache__` 不残留。

新增测试/fixture：

- `MBLinuxAssetPipelineTests`：+`DDSFormat_RecognizesLegacyUncompressedFormats`、
  `DDSPostprocessor_ProcessesUncompressedDdsWithoutFormatError`、
  `DDSPostprocessor_ConvertsLegacyL16ToRgba8`、`TexConv_UncompressedDdsToPng_ProducesRgbaPng`；
- `MBLinuxTerrainGeneratorTests`：+`CompareTerrainScript_UsesNumericToleranceForHeightmap`；
- `tests/linux/fixtures/dds/`：+`uncompressed_bgra8.dds`、`uncompressed_l16.dds` 与
  对应 Wine 基线；
- `smoke_tools.sh`：增加未压缩 BGRA8 修复/PNG、L16→BGRA8 转换、地形容差自检；
  Phase 2 增加 Python 2 源码探针断言与转换后无 `__pycache__`/源文件污染检查；
- `MBLinuxToolsTests`：+ `MsConverter_ConvertsLegacyPython2Sources_WithCleanStdoutAndSource`；
  `tests/linux/fixtures/Module_system/{Flora_kinds,Ground_specs,Skyboxes,header_troops}.py`
  加入真实 Module System 风格的 Python 2 `print`/`xrange` 探针（数据输出不变，仍与
  Windows 基线逐字段匹配；`smoke_tools.sh` 自动覆盖 20 个转换器）。

## 8. 验证命令与结果

- `bash scripts/linux/smoke_tools.sh`：PASS（SCO、ms_converter 20/20 真实 Python 2 风格
  fixture 转换并与 Windows 基线匹配、texconv 未压缩用例、brf_sync、TerrainGenerator、地形容差自检）。
- `bash scripts/linux/verify.sh`：PASS（release checks 13 项（含 `_py2compat.py` 无 `lib2to3` 依赖与翻译器功能探针）、smoke、
  编译 0 error、EditMode **73/73**：既有 67 + 前序真实回归 5 + Phase 2 新增 1）。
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
  # Phase 2：真实 Native 资产 + 官方 Module System 1.171 数据完整导入
  UMB_REAL_WARBAND_ROOT="<Warband>" UMB_REAL_WORK_DIR="<Logs/real-mod-regression/unity>" \
    UMB_REAL_MODULE_SYSTEM="<官方 Module System 1.171 解压根目录>" UMB_REAL_MODULE=Native \
    Unity -batchmode -nographics -projectPath . \
    -executeMethod MBRealModRegression.RunModuleSystemImportBatch
  ```
- 日志/结果路径：
  - 无头验证：`Logs/linux-release.log`、`Logs/linux-smoke.log`、`Logs/linux-compile.log`、
    `Logs/linux-tests.log`、`TestResults/editmode.xml`
  - GPU：`Logs/gpu-verification.json`、`Logs/linux-gpu.log`
  - 真实回归 Phase 1/场景/GPU：`Logs/real-mod-regression/unity/{native-import,scene-pipeline,compute,terrain_drift,module_structure,dds_audit}.json`
    与对应 `*.log`；探针汇总 `terrain_probe_summary.json`、`dds_uncompressed_matrix_summary.json`
    （均位于 `Logs/real-mod-regression/unity/`；游戏衍生的解包/高度图/纹理副本已清理）
  - 真实回归 Phase 2：`Logs/real-mod-regression/unity/module-system-import.json`、
    `module-system-import.log`、`module-system-converters.json`（20 个 converter 真实结果与
    Windows 基线比较）；下载的官方 Module System 1.171 压缩包与只读解压副本保留在忽略目录
    `Logs/real-mod-regression/module_system_1171/`（不入库）

## 9. 未覆盖项、已知差异与桌面补验路径

1. **Steam Native 仍无 `Module_system`；Phase 2 使用官方 1.171 源码**：已下载 TaleWorlds
   官方 Module System 1.171 并在本地只读验证真实 `.py` 转换与完整导入（第 4 节）；
   NW/VC 仍仅为 WSE2 着色器目录，不可导入。官方压缩包内无明确 LICENSE/EULA 文本；本次未入库、
   未分发。若发布物需要附带 Module System 源码，或需要在 Python 3 下直接运行官方
   `process_*.py` 打包脚本（2 个还存在 tab/空格混用），授权与兼容方案待用户决策。
2. **桌面交互与真实地形视觉预览**：Unity 窗口点击/对话框/文件夹选择器、重启持久化、
   真实场景在桌面 GPU 下的 Erosion/Tint 预览与截图仍未完成（用户验收记录第 6 步 PARTIAL）；
   已更新 `docs/linux/desktop-gui-acceptance.md` 的补验清单。
3. **Windows 真机回归未做**：本次用 Wine 原 exe 做开发期基线，未在 Windows Unity 真机验证；
   已更新 `docs/linux/windows-regression-checklist.md`。L16 天空盒转换后与 Wine 基线存在
   ≤1 个 8-bit LSB 的舍入差异（尺寸/格式/mip/头一致）。
4. **非方形高度图 compute API**：`TerrainErosionProcessor.ProcessHeightmap` 仅支持方形数组，
   真实非方形场景未做 compute（生产 Unity Terrain 路径为方形）。
5. **许可证/授权决策仍为用户事项**（未替用户决定）：`TerrainGenerator` 上游无 LICENSE、
   `brf_sync` GPL-2.0 与 vcglib GPL-3.0 兼容性、`ms_converter` 恢复代码授权；Phase 2 使用的
   TaleWorlds Module System 1.171 压缩包内无明确许可文本，本次仅本地只读使用且未入库；
   详见 `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md`。
6. **Phase 2 已知显示差异**：真实 `items_full.json` 与 Windows 基线存在 258 处重复 bit 别名的
   符号名差异（`itc_pike`/`itc_greatlance` 等 4 组；底层数值 flags 完全相同，受 Python 2 字典
   遍历顺序影响，Unity 解码读取数值位）；各 JSON 中 Python 2 `hex(long)` 尾缀 `L` 已统一归一化
   比较。详见 4.3。

## 10. 桌面补验路径（简明）

1. 启动桌面 Unity（非 `-nographics`），打开工程，执行
   `MBToolset → Diagnostics → Run GPU / Shader Verification`，确认全绿并保存
   `Logs/gpu-verification.json`。
2. 按更新后的 `docs/linux/desktop-gui-acceptance.md`：对真实 Warband 目录执行 Native
   导入（Steam 无 `Module_system` 时仅资产阶段；完整 Phase 2 需另行准备合法的本地
   Module System 1.171 源码目录并在 GUI 中选择/配置，无头完整链路已由第 4 节驱动验证），
   并在真实场景的 Erosion/Tint tab 触发一次预览与截图。
3. 按 `docs/linux/windows-regression-checklist.md` 在 Windows 真机复核 6 个原 `.exe` 与真实
   模块导入/场景链路；把结果补充到发布验收记录（不要修改既有用户验收记录文件）。
