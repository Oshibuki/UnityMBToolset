# Windows 回归发布前手动 Checklist（UMB-L20 / UMB-L22）

Linux 改动保持了 Windows 既有路径不变：`MBToolResolver` 在 Windows 仍返回原有
`ExternalTools/**.exe`；只删除了计划中确认未使用的 Windows 资产（`mb_data_to_json.exe`、
`mab_sco_unpacked_reindex.exe`、`mab_sco_unpacked_raise_height.exe`、`python38.dll`、
`mab_sco_mo_remap_all_with_log.ps1`）与死代码 `BRFProcessHandler.cs`。托管 Windows runner
没有 Unity 许可证，因此每次发布前在 Windows 真机执行以下步骤并留档：

1. **工程构建**：Unity 6000.6.12f1 打开工程，Console 无 `error CS`；运行 EditMode 测试全绿
   （含既有 57 个与迭代 5 新增测试）。
2. **Windows 工具路径**：预检/设置页确认 6 个工具指向原 `.exe` 路径且存在：
   `texconv.exe`、`Converters/ms_converter.exe`、`MabScoTools/mab_sco_unpack.exe`、
   `MabScoTools/mab_sco_repack.exe`、`TerrainGenerator/TerrainGenerator.exe`、`BrfSync/brf_sync.exe`。
3. **Warband 路径**：配置含 `mb_warband.exe` 的目录，Settings 验证通过；`Native` 可正常初始化。
4. **模块导入向导**：在 Windows 上用 `mb_warband.exe` 目录和一个合法的自定义模块跑完整向导
   （Import Resources → Textures → Materials → BRF Data → JSON → ScriptableObjects → Prefab），
   Console 无 `not found at` / `.exe` 相关错误。
5. **BRF / SCO / DDS / 地形**：各执行一次真实操作，确认 `brf_sync.exe`、`mab_sco_unpack.exe` /
   `mab_sco_repack.exe`、`texconv.exe`、`TerrainGenerator.exe` 可被调用（真实 Windows WIC 像素
   差异见 `PROVENANCE.md`）。
6. **场景编辑器**：打开场景编辑器各 tab（General/Heightmap/Decorator/Erosion/Tint/Export），
   在 Windows 桌面 GPU 下 Erosion 与 Tint 预览正常，与 Linux 软件 GL 验证结果对照。
7. **记录**：保存 Console 日志/截图；如发现回归，在发布记录中标明失败项与复现步骤。
