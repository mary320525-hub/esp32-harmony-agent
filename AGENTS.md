# AGENTS.md — 给接手这个仓库的 AI / 开发者的说明

先读 `docs/AGENT.md`（agent 层怎么用）和 `docs/FINDINGS.md`（踩过的坑，别再踩）。
这份文件只讲**干活的规矩**。

## 硬规则（违反会泄露隐私或弄坏设备）

1. **绝不提交**：截图（`*.jpeg`）、控件树（`*.json` 里的布局）、`config.json`、`.board-backup/`、`.agent/`。
   板子的 `config.json` 里有明文 Wi-Fi 密码；`.gitignore` 已覆盖，别为了"方便"去掉。
2. **绝不提交密钥**。GitHub token 只经环境变量传入，不写文件、不进命令行历史。
3. 动板子前先备份：`python tools/deploy.py`（自动备份，`--restore` 还原）。
4. 手机上的真实任务（发消息、装应用、改设置）必须先问人。

## 常用命令

```powershell
python -m unittest discover -s tests     # 单测，不需要硬件
python tools/selftest.py                 # 真机自检（只翻页+断言，不碰 App）
python tools/mcp_smoke.py                # MCP 往返自检
python -m harmony_agent status           # 链路体检
python tools/deploy.py --dry-run         # 看部署计划
```

## 代码约定

- 文档用中文，代码注释/docstring 用英文；注释解释**为什么**，不复述代码。
- `harmony_agent/` 只依赖标准库 + pyserial；不要为了小功能引入框架。
- 新增动作 = 在 `Device` 加 `_do_<name>`，同步更新 `mcp_server._ACTION_SCHEMA` 的 enum。
- 改解析逻辑必须补 `tests/test_core.py` 的用例（用合成控件树，不要连真机）。

## 三个真实约束（代码里已有对策，改动时别破坏）

1. `mpremote` 每次连接都会软复位板子 → 别用「写 boot.py 就常驻」的思路，
   走 `harmony_agent/repl.py` 的常驻会话。
2. `hdc tconn` 只对**同一个进程**有效 → 所有 hdc 调用前都要在本进程内重连。
3. HDC 掉线时返回码仍是 0、但不产出文件 → 判断成功要看产物（文件大小/内容），不看返回码。

## 提交前

- [ ] `python -m unittest discover -s tests` 全绿
- [ ] 没有把截图/密钥/备份目录带进暂存区（`git status` 看一眼）
- [ ] 如果改了协议或工具，同步更新 `docs/AGENT.md` 与 `docs/STATUS.md`
