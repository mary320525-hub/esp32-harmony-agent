# esp32-harmony-agent

**用 ESP32-S3 伪装成 USB HID 设备，物理操控鸿蒙手机；用 HDC 无线截图当「眼睛」，形成「看见 → 判断 → 动手 → 再看见」的闭环。**

> **2026-12-03：它已经不只是脚本了。** 新增 `harmony_agent` 包 + MCP 服务，AI 可以直接接管这台手机：
> **按元素操作**（不猜坐标）、**观察编号**（动作必须绑定当前屏幕）、**动作后强制复查**。
> 49 个离线单测、真机验收 11/11、MCP 往返 5/5；命令往返从 2.4s 降到 0.015s。
> 详见 [docs/AGENT.md](docs/AGENT.md)，一分钟上手看[下面](#让-ai-接管agent-层)。

灵感来自 [esp32-iphone-agent](https://github.com/onehumanbeing/esp32-iphone-agent)（MIT）：那套架构里「眼睛」是 AirPlay 屏幕镜像、「手」是 USB HID、「脑」是 Agent。鸿蒙没有 AirPlay、也不能直接投屏到 ESP32，所以本项目把眼睛换成了 **HDC 无线截图**，脑由 PC 侧的 Agent 兼任。

> 这不是一个「手机上也能做的事」的遥控器。它模拟的是**真实硬件输入**：USB 键盘、鼠标、触摸屏。手机不需要装任何 App、不需要 root、不需要联网授权。

---

## 现在能做什么（均已实机验证）

| 能力 | 状态 | 证据 |
|---|---|---|
| USB HID 键盘输入 | ✅ | 手机备忘录里打出 `hello123`，手机回发 keyboard LED report |
| USB HID 鼠标点击 | ✅ | 点中「返回」箭头，备忘录编辑页 → 列表页，HDC 截图确认 |
| USB HID **触摸屏**点击 | ✅ | 绝对坐标点 (108,210) 生效，开发者选项 → 上级页面 |
| **底部上滑回桌面** | ✅ | 换成触摸屏身份后一次成功 |
| HDC 无线截图 + 掉线自愈 | ✅ | `shot.ps1`，1320×2232 JPEG |
| UI 控件树导出 + 内容级断言 | ✅ | `uitest dumpLayout` + `verify.py` |
| 复合设备（触摸屏 + 键盘） | ✅ | 同一次枚举内 `taptype`：点开设置 + 打字上屏，UI 树双断言 |
| **中文输入（拼音驱动）** | ✅ | `type fuhe3` = 拼音 + 选词，打出「复合设备实验成功」 |
| **完整自动流程（7 步严格验收）** | ✅ | 回桌面 → 翻页找备忘录 → 新建 → 输入中文 → `verify.py` 断言 PASS |
| **元素级寻址 + 观察编号协议** | ✅ | `tools/selftest.py` 11/11，16.2s（HarmonyOS 7 / VOL-AL00） |
| **MCP 服务（4 个工具）** | ✅ | `tools/mcp_smoke.py` 5/5 往返 |
| **拔线识别 + 自动降级** | ✅ | `probe`：插着 `send_report=True/0ms`，拔了 `False`；自动改走 HDC |
| **真实 App 全链路** | ✅ | 备忘录：新建 → 写中文 → 断言 → 长按删除 → 计数 7→6 |

**最关键的一条结论**：鼠标拖拽做不了「底部上滑回桌面」，换成**触摸屏身份**就能做。区别不在速度或参数，而在事件来源——系统导航手势只认 `SOURCE_TOUCHSCREEN`，鼠标是 `SOURCE_MOUSE`，身份不对就不进手势识别。

---

## 硬件与接线

```
        ┌──────────────────────────┐
        │   ESP32-S3-N16R8         │
        │                          │
 PC ────┤ COM 口 (CH343, COM9)     │  ← 下指令 / MicroPython REPL
        │                          │
 手机 ──┤ USB 口 (原生 303A:1001)  │  ← 伪装成 HID 设备（手）
        └──────────────────────────┘
              ▲
              │ Wi-Fi（无线调试）
              ▼
             PC  ← HDC 截图（眼）
```

两个 USB 口**必须分工**：COM 口接电脑，标 `USB` 的原生口接手机。改 USB 设备身份不会让板子失联，这是整套方案能反复试错的基础。

- 板子：ESP32-S3-N16R8，16MB Flash / 8MB Octal PSRAM / rev v0.2
- 手机：HarmonyOS 7，屏幕 **1320 × 2232**，需开开发者模式 + USB 调试 + 无线调试
- 固件：MicroPython v1.29.0 `ESP32_GENERIC_S3-SPIRAM_OCT`（八线 PSRAM **必须**用 OCT 变体）
- PC：Windows + Python（esptool / mpremote）+ `hdc.exe`

完整环境搭建见 [`docs/SETUP.md`](docs/SETUP.md)。

---

## 快速开始

```bash
# 1. 把板内模块推上去（一次性）
python -m mpremote connect COM9 fs cp board/combo.py :combo.py
#    board/lib/usb/device/ 整个目录也要推到板内 :lib/usb/device/

# 2. 触摸：上滑回桌面 / 点坐标 / 下拉通知栏
python host/touchctl.py home
python host/touchctl.py tap 108 210
python host/touchctl.py notify

# 3. 复合设备（触摸 + 键盘）
python host/comboctl.py init
python host/comboctl.py tap 108 210
python host/comboctl.py type COMBO-OK-2026
python host/comboctl.py home

# 4. 中文输入：拼音 + 选词数字放同一次调用
python host/comboctl.py type fuhe3        # → 「复合」

# 5. 抓屏（PowerShell）
powershell -File host/shot.ps1 -Out screen.jpeg -Target 192.168.1.103:36689

# 6. 内容级断言：不看画面变化，直接读 UI 树里有没有这段文字
python host/verify.py "全部备忘" "hello123"
```

所有脚本的路径、串口号、无线调试地址都可用环境变量覆盖（见 `docs/SETUP.md`），默认值对应作者本机环境。

---

## 让 AI 接管（agent 层）

上面是「一条命令一个动作」的工具。要让 agent 自己跑
**看 → 判断 → 动手 → 再验证**，用 `harmony_agent`——它把眼和手封成一套有约束的协议，
并对外暴露 MCP，Codex / Claude Code / DSH 都能直接接管这台手机。

```powershell
python -m pip install -e .                      # 只多依赖 pyserial
python -m harmony_agent status                  # 链路体检（手机 + 板子 + 通道）
python -m harmony_agent observe --limit 40      # 截图 + 控件树，带观察编号
python -m harmony_agent tap --text 备忘录        # 按文字点，不用猜坐标
python -m harmony_agent expect "全部备忘"        # 内容断言，退出码 0/1
python -m harmony_agent mcp                     # 起 MCP 服务，交给 agent
python -m harmony_agent run "在备忘录里新建一条"  # 接上视觉模型，让模型自己跑（需先配模型）
```

三条规矩（这是它比裸脚本可靠的原因）：

1. 每次观察有编号，**元素编号只在这一次观察内有效**；
2. 一个动作必须绑定当前观察，过期/复用/旧编号一律拒绝；
3. 动作返回 `ok` 只代表「输入已送达」，界面是否变化必须**再观察验证**。

实测（HarmonyOS 7 / VOL-AL00）：真机验收 11/11 通过、单测 30 个、MCP 往返 5/5；
命令往返从 2.4s 降到 0.015s（常驻 REPL 会话，设备只枚举一次）。

协议细节、MCP 工具表、配置项、排查表、以及「哪些还没验证」都在
[`docs/AGENT.md`](docs/AGENT.md)。真机自检：`python tools/selftest.py`。

---

## 目录

```
README.md            本文件
.gitignore           排除截图 / 布局 / 固件 / 大二进制（含隐私，不入库）
docs/
  STATUS.md          当前状态、里程碑时间线、当前卡点、下一步
  FINDINGS.md        技术结论与踩坑全记录（本项目最值钱的部分）
  SETUP.md           环境搭建与接线
  AGENT.md           agent 层：协议、CLI、MCP 接入、诚实的边界
  recipes/           单个场景的操作配方（如微信文件传输助手）
board/               烧进 / 拷进 ESP32 的内容
  combo.py           复合 HID 设备模块（触摸屏 + 键盘）
  boot.py            开机初始化复合设备（插上手机即成为 HID）
  main.py            空壳入口，把 REPL 留给主机
  lib/usb/device/    MicroPython USB HID 库
harmony_agent/       agent 层（Python 包，无第三方依赖，除 pyserial）
  config.py          配置：参数 > 环境变量 > 文件 > 自动发现
  hdc.py             眼：截图 / 控件树 / uitest 兜底，带重连与产物校验
  repl.py            手：常驻 MicroPython raw REPL 会话
  board.py           手：HID 动作封装（tap/swipe/type/key）
  uitree.py          控件树模型：元素寻址、屏幕状态识别
  device.py          观察 → 动作 → 再观察（编号、过期、单次使用）
  mcp_server.py      MCP stdio 服务（status/observe/action/stop）
host/                PC 侧单项工具（下指令、抓屏、断言）
tools/               部署 / 真机自检 / MCP 自检
tests/               单测（不需要手机和板子）
experiments/         历史实验脚本，WIP，仅供追溯
```

---

## 已知限制（诚实说明）

1. **锁屏 / AOD 态下 USB HID 被挂起**。已复核钉死：亮屏态两个中断端点 `send=True elapsed=0ms` 完全不堵；锁屏/AOD 态「第一帧后 `busy=True` 全堵死」——手机停止轮询端点。实操口诀：遇到「没反应」先跑 `python host/comboctl.py diag`，busy=True 就是手机没收，别调手势参数。锁屏下先用 HDC `keyEvent Power` 唤醒（环境准备）。
2. ~~每次命令都会重新枚举 USB~~ → **agent 层已解决**：`harmony_agent` 用常驻 REPL 会话，设备只枚举一次，
   拼音组合区也不再被清空（见 `FINDINGS.md` #18）。`host/comboctl.py` 这类老脚本仍然是一条命令一次枚举。
3. **纯 ASCII 会被拼音模式吃掉**（`wbcombo` → 「我不聪明博」）。要原样 ASCII 需切输入法英文模式（未验证）。
4. `dumpLayout` 坐标在页面滚动后有偏移；桌面图标要点**容器中心**（`harmony_agent` 的元素寻址已自动上溯可点容器）。
5. 一次性丢键监控已加入 `combo.type_text`（`failed:` 字样），但 HID 报告层没有重传机制。
6. **agent 层还没有视觉兜底**：目前靠控件树，`include_image` 已预留但没接视觉模型；
   也没有多分辨率支持（描述符里 1320×2232 是硬编码）。

详见 `docs/STATUS.md`、`docs/FINDINGS.md`（18 条实机结论）与 `docs/AGENT.md`。

---

## 关于隐私

`experiments/` 与本地工程目录里的截图、UI 布局 JSON 包含通知内容、考勤组件、锁屏信息等个人数据，**一律不入库**（已在 `.gitignore` 排除）。锁屏密码等凭据从不写入任何文件，只作为一次性命令行参数传入。

---

## 开源协议

本项目采用 [MIT License](LICENSE)。第三方代码见各自许可：

- `board/lib/usb/device/` 来自 [micropython-lib](https://github.com/micropython/micropython-lib)（MIT）
- 架构思路参考 [esp32-iphone-agent](https://github.com/onehumanbeing/esp32-iphone-agent)（MIT）

---

## 目标

做一个「ESP32 当手、HDC 截图当眼」的鸿蒙手机物理 Agent。当前核心闭环已全部实机验证（见上表）；下一步方向见 `docs/STATUS.md`。
