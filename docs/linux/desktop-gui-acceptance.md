# Linux 桌面 GUI 手工验收（UMB-L15 / UMB-L23）

无头验证（`bash scripts/linux/verify.sh`）只能驱动导入向导的数据链路（同一套向导步骤，经
`MBModuleImportWizard.RunAutomatedImport`），**不能**覆盖以下依赖交互式编辑器/桌面环境的部分：

- Unity 编辑器窗口渲染、按钮点击、文本框与文件夹选择器（`OpenFolderPanel`/`OpenFilePanel`）；
- `EditorUtility.DisplayDialog` 确认对话框（重导入确认、完成提示）；
- 关闭并重新启动 Unity 后从磁盘重新加载所有生成的资产（无丢失引用）；
- Unity 桌面图形设备下的场景视图渲染、Erosion/Tint 预览截图（见 `gpu-shader-verification.md`）。

这些步骤需要在一台带桌面会话的 Linux 机器上手工执行。以下清单用于发布前验收。

## 准备

1. `bash scripts/linux/setup-tools.sh`（或 `--check`）应输出 `PASS`。
2. 安装并激活 Unity 6000.6.12f1 Linux Editor。
3. 生成纯合成样本（不含游戏资源）：

   ```bash
   bash scripts/linux/prepare-synthetic-module.sh /tmp/umb-synthetic-warband
   ```

   该目录包含 `mb_warband_linux`、`Modules/Native`（含 `Module_system`、`module.ini`）、
   `Modules/SyntheticLinuxModule`（含 `Module_system`、`module.ini`、`Resource/synthetic.brf`、
   `Textures/tex_diffuse.dds`、`tex_normal.dds`）、`CommonRes/synthetic.brf` 与全局 `Textures/`。

   如需同时验收真实模块/真实场景，可把第 3 步目录换成你本地合法安装的 Warband 路径，并对其中的
   `Native` 与自定义模块执行相同步骤（不要提交任何游戏资源）。Steam 安装的 `Native` 只有编译
   后的 `.txt`，没有 `Module_system`，因此向导只能完成到资产阶段（Phase 1）；`Napoleonic Wars`
   与 `Viking Conquest` 目录仅含 WSE2 着色器，不是可导入模块。真实模块/场景的可自动化回归结果
   见 `docs/linux/real-mod-regression.md`。

## 验收步骤

1. **打开工程与编译**：用 Unity 打开该工程，Console 无 `error CS`，菜单出现 `MBToolset`。
2. **Linux 预检**：`MBToolset → Diagnostics → Linux Preflight`。
   - Platform = Linux，Project Version = 6000.6.12f1；
   - 6 个工具（texconv、ms_converter、mab_sco_unpack、mab_sco_repack、TerrainGenerator、brf_sync）
     均显示 `[Available]`，路径位于 `Assets/MBEditor/ExternalTools/linux/`，无 `.exe` 路径；
   - 未配置路径时 Warband Valid=False 且不抛异常；配置后显示 Valid（Linux 目录提示 `mb_warband_linux found`）。
3. **设置路径**：`MBToolset → Settings`，Path 填入 `/tmp/umb-synthetic-warband`（或真实 Warband 目录），
   点击验证/打开，界面不报错，帮助文本同时说明 `mb_warband_linux` 与 Proton `mb_warband.exe` 示例。
4. **Native 初始化**：
   - 在 Settings 点击 `Begin Native Import`，进入内嵌向导；
   - 在 `Configure Module System Path` 填入 `/tmp/umb-synthetic-warband/Modules/Native/Module_system`，
     点 `Scan`，显示 `Module files found: 20/20`；
   - 依次点击各步骤 Run（Import Resources → Import Textures → Create Materials → Populate BRF Data →
     Convert To JSON → Create ScriptableObjects → Create BRF DataBase → Assign Materials →
     Create Terrain Palette → Create Models → Create Prefabs），全部显示 ✓；
   - 全程 Console 无 `.exe not found`、`not found at`、`Tool not found` 类错误；
   - 完成后 Settings 显示 `Native module fully imported`。
5. **导入合成模块**：`MBToolset → Import Module`。
   - 模块列表出现 `SyntheticLinuxModule`（`module.ini` 被识别），不出现 `Native`；
   - 点击 `Import Module`，在向导中扫描并配置 Module System 路径
     `/tmp/umb-synthetic-warband/Modules/SyntheticLinuxModule/Module_system`，
     `Module files found: 20/20`；
   - 逐步 Run 所有步骤至 `Import Complete`，界面显示 `SyntheticLinuxModule import complete ✔`；
   - Project 窗口检查生成的资产：`Assets/MBModules/SyntheticLinuxModule/DataBase/JSON/` 有 20 个
     `*_full.json`；`Resource/synthetic/` 有 `data.json`、`synthetic.asset`、`Textures/`（2 个 DDS）、
     `Materials/mat_synthetic.mat`、`Prefabs/`；`Configs/BRFDataBase.asset` 与
     `Configs/SyntheticLinuxModule_TerrainPalette.asset` 存在；
   - 在 Inspector 随机点开 `itm_dummy`、`kingdom_1`、`mat_synthetic` 与一个 prefab，确认引用不为 Missing。
6. **场景/地形（真实模块路径下更完整，当前桌面验收 PARTIAL 项）**：
   - 打开 Scene Editor，确认 General/Heightmap/Decorator/Erosion/Tint/Export 等 tab 可切换且无平台异常；
   - Erosion tab 在桌面 GPU 下显示正常（无 "GPU compute unavailable" 警告），Tint tab 能生成预览；
   - **真实地形补验**：导入一个真实 Native 场景（例如 `scn_village_1`，地形 hash 见
     `Modules/Native/scenes.txt`）后，在 Erosion/Tint tab 实际触发一次预览并保存截图/日志；
     Xvfb+llvmpipe 下真实高度图数据级 Erosion/Tint compute 已通过
     （`docs/linux/real-mod-regression.md`），但桌面物理 GPU 的真实 Terrain 预览仍需人工确认；
   - 用合成 SCO（`tests/linux/fixtures/scn_synthetic.sco`）或真实 SCO 导入场景、生成地形并
     Repack/Export，与 `docs/linux/iteration-4-verification.md` / `real-mod-regression.md` 记录一致。
7. **重启持久化**：关闭 Unity 编辑器，重新打开工程。
   - `SyntheticLinuxModule` 的 JSON/DataBase/Resource/Materials/Prefabs 资产仍可加载，无 Missing 引用；
   - 再次打开 `MBToolset → Import Module` 显示 `(Already Imported)`，不会丢失向导状态。
8. **记录**：保存截图/Console 日志路径到验收记录；发现失败项按实际现象记录，不要以无头测试通过代替。

## 已知无法在无头环境验证的项目

- 上述所有 GUI 点击、对话框、文件夹选择器；
- 重启 Unity 后的引用完整性（自动化测试只做到 `AssetDatabase.Refresh()` 后从磁盘重新加载）；
- 图形设备下的场景渲染与截图对比（见 `gpu-shader-verification.md`）；
- 真实 Windows 真机行为（见 `windows-regression-checklist.md`）。
