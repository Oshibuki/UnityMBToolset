# Iteration 3 验证记录（UMB-L12 / UMB-L13）

## 范围

- **UMB-L13（DDS / texconv）**：Linux 原生 `texconv`（DirectXTex oct2024 Linux 构建 + C# 所需
  子集 CLI），覆盖 `-m`/`-keepcoverage` mipmap 修复、`-w`/`-h` 尺寸修复、DDS→PNG。
- **UMB-L12（BRF / brf_sync）**：Linux 原生 `brf_sync`（OpenBRF 衍生 Qt-free 源码 CMake 构建），
  覆盖 `info` / `export` / `import`。
- 交付物位于 `Assets/MBEditor/ExternalTools/linux/{texconv,brf_sync}`；来源、许可证、构建脚本与
  本地补丁见 `Assets/MBEditor/ExternalTools/linux/PROVENANCE.md` 及 `native/`。

## 验证命令

```bash
# 1) 工具 smoke（无 Wine）
bash scripts/linux/smoke_tools.sh

# 2) 完整验证：smoke + Unity 编译 + EditMode 测试
bash scripts/linux/verify.sh
```

`verify.sh` 依次产出：

- `Logs/linux-smoke.log`
- `Logs/linux-compile.log`
- `Logs/linux-tests.log`
- `TestResults/editmode.xml`

## 基线对照结果

| 用例 | Windows 基线（Wine 11 运行原 exe） | Linux 原生输出 | 结果 |
|---|---|---|---|
| DDS mip 修复 BC1 16×16（`-m 5`） | 16×16, 5 mips, DXT1 | 16×16, 5 mips, DXT1 | 字节一致 + 像素一致 |
| DDS mip 修复 BC3 16×16 含 alpha（`-m 5`） | 16×16, 5 mips, DXT5 | 16×16, 5 mips, DXT5 | 字节一致 + 像素一致 |
| DDS 尺寸修复 BC1 6×5（`-w 8 -h 8`） | 8×8, 4 mips, DXT1 | 8×8, 4 mips, DXT1 | 字节一致 + 像素一致 |
| DDS→PNG BC1/BC2/BC3（`-ft png -srgb`） | RGBA8 8×8 | RGBA8 8×8 | 像素逐一致（PNG 容器字节因编码器不同） |
| brf_sync `import` 合成源目录 | 1319 B `synthetic.brf` | 同左 | 逐字节一致 |
| brf_sync `info` | data.json（CRLF） | data.json（LF） | JSON 语义一致* |
| brf_sync `export` | data.json + OBJ/SMD | 同左 | JSON 语义/文本一致* |
| brf_sync export→`import` | `reimport/synthetic.brf` | 同左 | 逐字节一致 |

\* 基线 JSON 中 manifold 碰撞体 primitive 的 `flags` 为上游未初始化内存，比较脚本按 0 归一化；
Linux 构建已初始化该字段为 0（见 PROVENANCE.md）。

## C# 调用链

- `DDSProccesHelpers` / `DDSPostprocessor` / `TerrainPalleteHelpers.DDSToPNG`：
  `MBToolResolver.Resolve(MBTool.TexConv)` → `ExternalTools/linux/texconv` → `MBProcessRunner`。
- `BRFSyncHandler`（`InfoBRF`/`ExportBRF`/`ImportToBRF`/`ExportAllBRFs`）、
  `BrfSyncExecutor`、`MBModuleImportWizard`：`MBToolResolver.Resolve(MBTool.BrfSync)` →
  `ExternalTools/linux/brf_sync` → `MBProcessRunner`。
- Windows 路径解析仍返回原 `texconv.exe` / `BrfSync/brf_sync.exe`，原 exe 未改动。

## 已知限制与风险

1. **Wine 基线过滤语义**：Wine 11 的 WIC 缩放器把 Fant 等模式回退为最近邻；本工具默认模式
   复刻该行为以匹配提交基线。真实 Windows 上 texconv 默认使用 WIC Fant，重采样/生成 mipmap
   的像素可能不同（尺寸/格式/mip 布局一致）。如后续需要真实 Windows WIC Fant 对齐或可选过滤
   模式，需在 `native/texconv/main.cpp` 增加对应过滤实现/参数；当前 CLI 仅接受 C# 调用所需的
   选项子集，未支持的选项会明确报错退出。
2. **brf_sync 许可证**：上游 brf_sync 为 GPL-2.0，其 vendored vcglib 为 GPL-3.0 文本（头文件
   多为 GPL-2-or-later），正式再分发前建议确认兼容性；依赖 nlohmann/json 为 MIT。
3. **brf_sync 本地补丁**：初始化 `BrfBodyPart::flags`（上游 UB），使 manifold primitive flags
   在 Linux 上确定输出 0；Windows 原 exe 未修改。
4. **大/异构真实资源**：目前基线仅覆盖合成 DXT1/DXT3/DXT5 + 简单 BRF 几何/骨架/动画；真实
   游戏资源（更多 BC 格式、加密/异常 DDS、复杂动画/碰撞体）需在用户提供合法本地模块后做
   实跑回归（可用 `MBTOOLSET_TOOLS_DIR` 指向 Linux 工具目录）。
5. `texconv` CLI 仅实现上述 C# 调用子集；未支持的选项会明确报错退出（非静默忽略）。
