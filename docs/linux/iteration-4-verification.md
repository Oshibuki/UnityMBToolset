# Iteration 4 验证记录（UMB-L14 / UMB-L16）

## 范围

- **UMB-L14（TerrainGenerator）**：Linux 原生
  `Assets/MBEditor/ExternalTools/linux/TerrainGenerator`，覆盖 `ExtractHashData` 使用的
  CLI 形态及输出：`heightmap.txt`、`normals.txt`、`layers_info.txt`、
  `region_config.txt`、`tlt_{rock,earth,green,riverbed}.txt`、`flora.json`（以及可选的
  flora CSV / 默认内置 flora 种类）。
- **UMB-L16（场景链路）**：合成场景的 SCO 解包、地形数据生成、修改/保持数据后的
  `MBSceneDataManager.RepackSCO`、props JSON 导出；C# 调用全部经
  `MBToolResolver` / `MBProcessRunner`，不调用任何 Windows `.exe` 或 Wine。
- **L15 准备**：模块导入所需的外置工具（SCO / ms_converter / texconv / brf_sync /
  TerrainGenerator）均已原生化并具备 resolver/runner 集成测试；模块导入向导的端到端样本
  导入仍属于 Iteration 5 范围。
- 交付物位于 `Assets/MBEditor/ExternalTools/linux/TerrainGenerator`，构建脚本
  `scripts/linux/build_terraingen.sh`，源码 `native/terraingen/`；来源、许可证与本地
  改动见 `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md` 与
  `native/terraingen/LINUX-PORT.md`。

## 验证命令

```bash
# 1) 工具 smoke（无 Wine）
bash scripts/linux/smoke_tools.sh

# 2) 完整验证：smoke + Unity 编译 + EditMode 测试
bash scripts/linux/verify.sh

# 3) 单独重建原生 TerrainGenerator
bash scripts/linux/build_terraingen.sh
```

最近一次 `verify.sh` 结果：

- Smoke：PASS（SCO / ms_converter / texconv / brf_sync / TerrainGenerator）
- Unity 6000.6.12f1 批处理编译：0 错误（警告为工程既有 warning）
- EditMode：`test-case count=57, passed=57, failed=0`

产出文件：

- `Logs/linux-smoke.log`
- `Logs/linux-compile.log`
- `Logs/linux-tests.log`
- `TestResults/editmode.xml`

## 基线对照结果（UMB-L14）

提交的合成基线位于 `tests/linux/fixtures/terraingen/`：Wine 11 运行原
`TerrainGenerator.exe`，输入合成 region 3 hash
`0x00000000364c8a1e80014050000060680001093200003039`，参数
`--flora --flora-json --flora-db flora_db.json`。

| 输出文件 | Windows 基线（Wine 11 + 原 exe） | Linux 原生输出 | 结果 |
|---|---|---|---|
| `heightmap.txt` | 41×41 高度网格 | 同左 | 数值一致（相对容差 `2e-5`；真实 hash 最大相对漂移约 `9.3e-6`） |
| `layers_info.txt` | region 3 / ground spec 列表 | 同左 | 文本一致 |
| `region_config.txt` | RegionType/Barrenness/ground specs | 同左 | 文本一致 |
| `normals.txt` | 41×41 法线网格 | 同左 | 数值一致（相对容差 `2e-5`） |
| `tlt_{rock,earth,green,riverbed}.txt` | 41×41 层权重 | 同左 | 数值一致（相对容差 `2e-5`） |
| `flora.json` | 合成 flora 数据库实例 | 同左 | 结构一致，数值容差 `1e-5` |

比较规则实现于 `scripts/linux/compare_terraingen.py`（`layers_info.txt`/`region_config.txt`
严格文本比较；`heightmap.txt`、`normals.txt`、`tlt_*.txt` 数值容差 `2e-5`——真实 Native
hash 的 `heightmap.txt` 实测存在最大约 `9.3e-6` 的 MSVC/libm 打印与舍入差，故已从严格文本
改为数值比较）。开发期还使用同一套 Wine 原 exe
基线验证了 10 个 region（3/2/4/5/11/10/12/13/1/9）、默认内置 flora 种类，以及
`fkf_align_with_ground`/`fkf_on_green_ground`/`fkf_rock_ground`/`fkf_guarantee` 与
`colony_properties` 等合成数据库组合；差异均在该脚本容差内（浮点最大误差约 `1e-6`，
为 MSVC 与 libstdc++/libm 的打印/舍入差）。这些扩展基线不随仓库提交，仓库只保留上述
region 3 基线用于 smoke 与 EditMode 回归。

说明：计划文档中列出的 `mesh.txt` 不由原 Windows `TerrainGenerator.exe` 生成（基线
文件集中无该文件），Linux 原生实现按原 exe 行为不输出 `mesh.txt`；C# 场景/地形代码使用
`heightmap.txt`、`normals.txt`、`layers_info.txt`、`region_config.txt`、`tlt_*.txt`、
`flora.json`。

## C# 调用链与场景联调（UMB-L16）

- `MBTerrainGeneratorHelpers.ExtractHashData` → `MBToolResolver.Resolve(MBTool.TerrainGenerator)`
  → `ExternalTools/linux/TerrainGenerator` → `MBProcessRunner`；
  `MBPathHelpers.MBTerrainGeneratorToolPath()` 返回同一路径。Windows 仍解析到原
  `TerrainGenerator/TerrainGenerator.exe`，原 exe 未改动。
- 调用点保持兼容：`MBSceneImporter.cs:768`、`MBSceneDataManager.cs:955`、
  `MBRegenerationHelper.cs:904` 的 `ExtractHashData` 调用参数未变。
- EditMode 测试 `MBLinuxTerrainGeneratorTests`（`Assets/MBEditor/Tests/EditMode/`）覆盖：
  1. 原生工具解析、可执行位与 usage 输出；
  2. `ExtractHashData` 输出与提交的 Wine 基线逐文件对照，以及
     `ReadHeightmap` / `ReadLayerFile` 读取结果；
  3. 合成场景链路：
     - `ScoHelpers.ExtractSco` 解包 `scn_synthetic.sco` → `ScoData/`；
     - `ExtractHashData` 生成 `GeneratorData/` 并读取高度图；
     - `MBSceneDataManager.RepackSCO()`（保持数据）输出与
       `sco_baseline/scn_synthetic_repacked.sco` **逐字节一致**，并复制到临时
       `SceneObj/`；
     - 修改 `ScoData/mission_objects.json`（`prop_barrel` → `prop_modified`）后再次
       `RepackSCO()`，重新解包可见修改值；
     - 创建最小 `MBEntryPoint` / `MBItem` 实体，`MBSceneDataManager.ExportProps` 写出
       `mission_objects_export.json`（`entry`/`item` 字段与坐标矩阵存在）；
  4. `SceneDataManagerTabRegistry` 初始化检查，确认 General/Heightmap/Decorator/Export
     等默认 tab 均注册且无平台异常（不渲染 GUI）。

## 已知限制与风险

1. **许可证状态**：上游核心 `Swyter/warband-terraingen`（commit
   `41e221857a55219d1e9ba01f08d255cc0fd5fc2d`）仓库内无 LICENSE 文件，README 仅致谢
   `@cmpxchg8b`/Swyter；原 Windows `TerrainGenerator.exe` 的 CLI/导出器/flora 扩展没有
   公开源码，本项目按原 exe 运行输出与反汇编行为重写。正式再分发前需确认上游授权及
   扩展行为复刻的法律风险。
2. **浮点打印/舍入容差**：MSVC 与 libstdc++/libm 在部分浮点打印/数学函数上存在约
   `1e-6` 级差异；已验证/记录容差为高度图/法线/图层 `2e-5`、`flora.json` 数值 `1e-5`。
   真实 13 个 Native hash 的实测最大相对差约 `9.3e-6`（见 `docs/linux/real-mod-regression.md`）。
   若要求逐字节一致，需要进一步复刻 MSVC 格式化/数学函数细节。
3. **手工 GUI 验收未执行**：当前验证环境为 Unity `-batchmode -nographics`，只验证了
   场景数据链路与 tab 注册表初始化；场景编辑器的图形界面 tab 打开/交互与截图/日志需在
   带桌面的 Linux 环境手工补做（这是 UMB-L16 验收标准第 4/5 项中尚未覆盖的部分）。
4. **L15 端到端导入**：各外置工具已原生可用，但模块导入向导从零导入样本模块仍留到
   Iteration 5 验证。
5. **真实游戏资源回归**：fixture 与基线全部为合成样本；真实模块/场景的复杂地形、flora
   数据库、SCO 变体还需在用户提供合法本地模块后实机回归（开发期 Wine 仅用于生成对照
   基线，不是交付工具运行时依赖）。
