# Agent 层：让 AI 接管这台手机

`harmony_agent` 是本项目的「脑干」——它把 HDC（眼）和 ESP32（手）封成一套**有约束的协议**，
让任意编码 agent（Codex / Claude Code / DSH…）通过 MCP 安全地操作手机。

旧脚本（`host/touchctl.py`、`host/comboctl.py`）仍然可用，它们是单条命令的工具；
agent 层加了四件旧脚本没有的东西：**观察编号、动作与观察绑定、元素寻址、状态识别**。

---

## 1. 三层结构

```
┌──────────────┐   ①观察（截图 + 控件树 + 编号）   ┌──────────────┐
│   脑 Brain    │ ───────────────────────────────▶ │  眼 Eyes     │  HDC 无线调试
│ 你的 agent/LLM│ ◀─────────────────────────────── │  hdc snapshot │  dumpLayout
└──────┬───────┘   ④再观察，用内容断言             └──────────────┘
       │ ②一个动作（带观察编号）
       ▼
┌──────────────┐   ③USB HID 报告                 ┌──────────────┐
│  手 Hands    │ ───────────────────────────────▶ │   手机        │
│ ESP32-S3 复合 │                                  │ HarmonyOS 7  │
└──────────────┘                                  └──────────────┘
```

眼和手是**两条独立通道**：手不依赖调试授权（真实 USB 输入），眼依赖无线调试。
任何一条断了，另一条仍然可解释地工作——`status` 会如实报告。

---

## 2. 协议：一条不容商量的规则

```
observe → action(observation_id) → observe（验证） → …
```

1. **观察有编号**。每次 `observe` 产生一个新的 `observation_id`，元素编号只在这次观察内有效。
2. **动作必须绑定当前观察**。用旧编号、用已消费的编号、超过 60 秒（`obs_ttl`）都会被拒绝。
3. **一个动作只做一件事**。返回 `ok:true` 只代表「输入已送达」，不代表「界面变了」——必须再 observe 验证。
4. **stop 无条件释放**。任何异常、犹豫、任务结束，都先 stop。

这条规则解决的是手机自动化最常见的失败模式：**眼睛看到的和手操作的不是同一屏**。
坐标点错一次、列表滚动一屏，后面的动作全错，而模型还以为成功了。

---

## 3. 元素寻址 > 像素坐标

鸿蒙的 `uitest dumpLayout` 给出真实控件树（文字、位置、可点、可勾选）。所以：

| 写法 | 例子 | 何时用 |
|---|---|---|
| 按元素编号 | `{"type":"tap","element":12}` | **首选**，最稳 |
| 按文字 | `{"type":"tap","text":"备忘录"}` | 人写指令时最直观 |
| 归一化坐标 | `{"type":"tap","x":500,"y":500}` | 无控件树的界面（画布/游戏） |
| 像素坐标 | `{"type":"tap","x":660,"y":1116,"space":"pixel"}` | 调试对照 |

两个细节：

- 归一化坐标是 **0..1000 覆盖整张截图**，不是像素。换分辨率不用改脚本。
- 按文字找到的是**文字节点**，真正可点的是它的容器。解析器会自动向上找 3 层内、面积不超过 6 倍的可点祖先
  （这是 `FINDINGS.md` #17 记的坑：点 label 边缘没反应，点容器中心才行）。

---

## 4. 安装与配置

```powershell
# 安装（只需要 pyserial；mpremote/esptool 是刷机和部署用的）
python -m pip install -e .
```

配置优先级：**命令行参数 > 环境变量 > `agent.config.json` > 自动发现 > 内置默认值**。

```json
{
  "hdc": "E:\\Tools\\HapInstaller\\...\\hdc.exe",
  "target": "192.168.1.104:34013",
  "com": "COM9",
  "python": "E:\\Projects\\esptool-env\\Scripts\\python.exe"
}
```

- 复制 `agent.config.example.json` 为 `agent.config.json`（已 gitignore）。
- 不想写文件就用环境变量：`WB_HDC` / `WB_TARGET` / `WB_COM` / `WB_PYTHON`（旧脚本用的是同一套变量）。
- 全部不配也能跑：`hdc` 从 PATH 找，手机目标从 `hdc list targets` 找、找不到就用上次成功的地址（`.agent/target.txt`），
  串口找 CH343/CH340，python 找能 `import mpremote` 的那个。
- 运行时产物（截图、历史、目标缓存）都在 **`.agent/`**，已 gitignore。

> 无线调试的 `IP:端口` 每次开关都会变。变了以后跑一次 `python -m harmony_agent status`，
> 如果报连接失败，把新的地址给它：`--target 192.168.x.x:xxxxx`，成功一次就会自动记住。

---

## 5. 命令行

```powershell
python -m harmony_agent status                    # 链路体检（会顺手把 HID 设备激活）
python -m harmony_agent observe --limit 40        # 截图 + 控件树，打印可点元素
python -m harmony_agent tap --text 备忘录          # 按文字点
python -m harmony_agent tap 12                    # 按编号点（编号来自上一次 observe）
python -m harmony_agent swipe 1100 1200 200 1200  # 像素坐标滑动
python -m harmony_agent text "hello"              # 打字（ASCII 走 HID，中文走 HDC）
python -m harmony_agent key BACK                  # 系统返回
python -m harmony_agent expect "全部备忘"          # 内容断言，退出码 0/1
python -m harmony_agent stop                      # 释放输入
python -m harmony_agent mcp                       # 启动 MCP stdio 服务
```

`--input hid|hdc|auto` 可强制控制通道：`hdc` 是**无板子降级模式**，
所有动作改走 `uitest uiInput`（点击/滑动/文本），适合先验证流程再上硬件。

---

## 6. MCP：把手机交给编码 agent

服务端只暴露 4 个工具，刻意不做大：

| 工具 | 作用 |
|---|---|
| `harmony_status` | 就绪状态：手机是否可达、板子是否枚举、当前观察、可用动作 |
| `harmony_observe` | 返回一张截图 + 控件树 + `observation_id`（图片按需） |
| `harmony_action` | 执行**一个**动作，必须带当前 `observation_id` |
| `harmony_stop` | 释放输入、作废观察 |

注册示例（Codex）：

```powershell
codex mcp add harmony_agent -- <python.exe 绝对路径> -m harmony_agent mcp
codex mcp get harmony_agent
```

Claude Code / 其他客户端：命令同样是 `<python> -m harmony_agent mcp`，stdio 传输。
DSH 里则作为 MCP server 连接。**新会话才会发现新工具**，注册后开新会话。

给 agent 的指令建议写成「先观察再动」：

```text
用 harmony_agent MCP 在备忘录里新建一条，内容包括「测试 OK」。
每次输入前先 harmony_observe 拿新编号，动作后必须再 observe 验证；
最后用控件树确认文本存在，然后调用 harmony_stop。
```

自检（不需要 MCP 客户端）：

```powershell
python tools/mcp_smoke.py          # initialize / tools/list / status / observe / stop
```

---

## 7. 性能：为什么快了 150 倍

| | 旧方式（每条命令一个 mpremote） | 现在（常驻 raw REPL） |
|---|---|---|
| 一次命令往返 | ~2.4 s | **~0.015 s** |
| 板内状态 | 每次连接被软复位，`combo._t` 丢失 | 保留，设备只枚举一次 |
| 输入法拼音组合区 | 每次被清空（`FINDINGS` #14） | 跨命令保留 |
| 手机侧 USB | 每条命令重新枚举一次 | 只枚举一次 |

原理：`mpremote` 每次连接都会软复位解释器（实测：上一次写的变量下一次 `NameError`）。
常驻方案是自己实现 MicroPython raw REPL 协议（`harmony_agent/repl.py`），保持一条串口会话不关。

> 所以 `boot.py` 里的开机初始化**不能**解决重枚举问题——它只对「不开主机、单独上电」的场景有意义。
> 详见 `FINDINGS.md` #18。

观察本身的耗时才是现在的瓶颈：`observe` 约 2.3 s（dumpLayout）+ 约 1 s（截图）。

---

## 8. 屏幕状态：agent 必须先知道自己在哪

`screen_kind` 由系统组件 id 推断（`ScreenLockRootComponent` / `SCBDesktop_*`），比看像素可靠：

| 值 | 含义 | agent 该做什么 |
|---|---|---|
| `home` | 桌面 | 可以翻页、点图标 |
| `app` | 某个应用内 | 按业务操作，注意返回栈 |
| `lockscreen` | 锁屏 | 不要瞎滑；需要人解锁 |
| `lockscreen-pin` | 密码盘已出现 | 同上 |

**锁屏是有意留给人的**：项目不保存、不自动输入 PIN（`unlock` 类命令需要显式传参，且不做持久化）。

---

## 9. 排查

| 现象 | 原因 / 处理 |
|---|---|
| `hdc ... failed: Not match target` | 跨进程的 tconn 失效。库已在每次调用内重连；手工排查时 `hdc tconn <t> -remove` 再 `hdc tconn <t>` |
| `phone_alive: false` | 手机锁屏太久/无线调试掉了/地址变了 → 解锁手机，`status --target 新地址` |
| `hid_open: false` | 手机没插在板子的原生 USB 口，或板子被别的程序占了串口 |
| `hid_open: true` 但怎么点都没反应 | `is_open()` 在**拔线之后仍然是 true**（陈旧状态）。跑 `python -m harmony_agent probe`：`send_report` 返回 `False` 就是主机没在取报告（线拔了 / 端点挂起）。`status` 里的 `input_effective` 显示实际生效的通道 |
| `input_effective: hdc` | 板子在手、但手机没插在板子上 → 动作自动改走 `uitest uiInput`。这是**正常降级**，不是故障 |
| `board repl failed` | 串口被 mpremote 占用（部署时会）；或板子没上电 → 关掉其它占用进程 |
| 动作 `ok:true` 但界面没变 | 正常现象：输入已送达≠界面响应。看 `screen_kind`，锁屏态 HID 会被系统忽略 |
| `observe` 超时 | 无线调试静默掉线；库内部已重试 3 次，仍失败就重新配网 |

---

## 10. 任务循环（模型驱动，可选）

前面所有命令都是「人给一步、机器走一步」。想让它自己跑完一个目标：

```powershell
$env:HARMONY_MODEL_BASE_URL = "https://你的端点/v1"
$env:HARMONY_MODEL          = "支持看图的模型名"
$env:HARMONY_API_KEY        = "sk-..."        # 只放环境变量，不落盘
python -m harmony_agent run "在备忘录里新建一条，内容写 测试 OK"
```

循环逻辑（`harmony_agent/agent.py`）：

```
observe → 模型只回一个 JSON 动作 → 校验（类型合法 + 绑定当前观察）→ 执行
        → 再 observe → 把「屏幕到底有没有变」喂回模型 → 直到 done / fail / 预算耗尽
```

安全边界：

- 模型只能选 `tap / long_press / swipe / text / key / home / notify / wait / done / fail`
- 未知动作在**碰手机之前**就被拒绝，且一定会 `stop`
- 默认 15 步 / 300 秒预算，超了就以 `max_steps` / `budget_exceeded` 结束
- 密钥只从环境变量读；报错信息里的 key 会被打码成 `<redacted>`

离线自测（不需要模型、也不需要手机）：

```powershell
python -m unittest tests.test_agent -v      # 假设备 + 脚本化模型
```

**状态**：骨架完成、16 个单测覆盖（含"未变化屏幕"、"未知动作拒绝"、"预算耗尽"、"模型给不出动作"），
但**还没接真模型在真机上跑过**——这是下一步，也是最需要真机的一段。

---

## 11. 诚实的边界

**已验证**（HarmonyOS 7.0.0.115 / VOL-AL00 / API 26）：

- 控件树观察、元素寻址、归一化坐标、屏幕状态识别
- HID 触摸点击/滑动、键盘 ASCII 输入
- 观察编号的过期与单次使用约束
- MCP 四个工具的 stdio 往返

**未验证 / 没做**：

- 任务循环的**真机**验证：`run` 的骨架已就位（provider + runner + 16 个离线单测），
  但还没接真模型在手机上跑过完整目标
- 多机、多分辨率（描述符里的 1320×2232 仍是硬编码，换机要改 `board/combo.py` 两处）
- 锁屏自动解锁（有意不做）
- 长任务循环、重试策略、预算控制（`esp32-android-agent` 有，我们还没有）
- 真实 App 的端到端任务（备忘录 7 步仍是人工编排，尚未改写成自动任务）
