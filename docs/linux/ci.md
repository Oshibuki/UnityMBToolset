# Linux CI 与主分支绿灯标准（UMB-L22）

CI 配置：`.github/workflows/linux-verify.yml`。

## 流水线结构

| Job | Runner | 内容 | 是否必需 |
|---|---|---|---|
| `linux-static` | `ubuntu-latest`（无需 Unity） | `setup-tools.sh`（依赖检查 + 可执行位）、`check_release.py`（死资产/文档/CI/工具与业务代码 `.exe` 引用检查）、`smoke_tools.sh`（5 组外置工具合成样本 smoke） | 是 |
| `linux-unity` | 自托管 Linux runner，标签 `[self-hosted, linux, unity-6000.6.12f1]` | `setup-tools.sh --check`、`verify.sh`（发布检查 + smoke + Unity 批处理编译 + EditMode 测试）；无论成功失败都上传 `Logs/` 与 `TestResults/` 为 `linux-verify-logs` artifact | 是 |
| `linux-gpu` | 可选自托管 runner，标签含 `xvfb`（或桌面显示） | 仅 `workflow_dispatch` 且勾选 `run_gpu` 时运行 `verify_gpu.sh`；上传 `Logs/gpu-verification.json` 与 `Logs/linux-gpu.log` | 可选（发布前手工触发/桌面验证） |

触发条件：推送到 `main`、任意 Pull Request、以及 `workflow_dispatch`。

## 自托管 Linux Unity runner 准备

1. 安装 **Unity 6000.6.12f1** Linux Editor 与 Unity Hub，并以运行 GitHub Actions runner 的用户完成许可证激活（批处理模式需要有效 license；无头环境可用 Unity 官方 license activation 流程或已登录的持久化许可证）。
2. 安装 `python3 >= 3.8`、`git`、`xvfb`（如需 GPU job 或 `xvfb-run`）。`linux-static` 在 GitHub 托管 `ubuntu-latest`（当前为 Ubuntu 26.04 / Python 3.14）上运行：`_py2compat.py` 已改为纯标准库实现，不依赖 Python 3.13 起移除的 `lib2to3`，Python 3.12/3.13/3.14 均可用。
3. 注册 GitHub Actions self-hosted runner，添加标签 `linux`、`unity-6000.6.12f1`（GPU job 另加 `xvfb`）。
4. 首次打开工程需要访问 Unity 包仓库与 GitHub（`com.chaser324.unity-wireframe`）；建议 runner 预拉取包缓存或保持网络可用。

本地等价验证（无需 GitHub）：

```bash
bash scripts/linux/setup-tools.sh
bash scripts/linux/verify.sh
# 可选 GPU/着色器检查：
bash scripts/linux/verify_gpu.sh
```

## 主分支绿灯标准

`main` 分支上的每次提交/合并须满足：

1. `linux-static` 与 `linux-unity` 两个必需检查均为绿色；
2. `verify.sh` 输出 `PASS: release checks OK, smoke OK, compile 0 errors, EditMode tests failed="0"`；
3. EditMode 测试失败数为 `0`（当前基线：既有 57 个 + 迭代 5 的 10 个 + 真实 Mod 回归补充的 5 个 + Phase 2 新增 1 个，共 73 个）；
4. `Logs/linux-release.log`、`Logs/linux-smoke.log`、`Logs/linux-compile.log`、`Logs/linux-tests.log` 与 `TestResults/editmode.xml` 在失败时可通过 workflow artifact `linux-verify-logs` 下载定位；
5. Windows 回归由发布前手动 checklist 覆盖（`docs/linux/windows-regression-checklist.md`），因为托管 Windows runner 没有 Unity 许可证。

## 失败日志与结果 XML

- `verify.sh` 任一步骤失败都会以非零退出码结束，并保留对应日志：
  - `Logs/linux-release.log`：发布静态检查/工具检查；
  - `Logs/linux-smoke.log`：外置工具 smoke；
  - `Logs/linux-compile.log`：Unity 编译日志（脚本扫描 `error CS` / `Scripts have compiler errors`）；
  - `Logs/linux-tests.log` 与 `TestResults/editmode.xml`：EditMode 测试日志与 NUnit XML。
- GitHub Actions 的 `Upload logs and EditMode test results` 步骤使用 `if: always()` 与 `actions/upload-artifact@v4`，失败时同样上传。
