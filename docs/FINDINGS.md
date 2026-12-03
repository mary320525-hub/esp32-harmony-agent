# 技术结论与踩坑全记录

这里记录的是**实机试出来的**结论，不是推测。每条尽量标明是「已验证」还是「推断/待复核」。

---

## 1. 事件来源决定能力边界（本项目最重要的一条）

| 身份 | 报告内容 | 手机认定 | 能做 | 不能做 |
|---|---|---|---|---|
| 鼠标 | 相对位移 `dx,dy`（±127/次） | `SOURCE_MOUSE` | 点击、悬停、移动指针 | 系统导航手势（上滑回桌面、下拉通知栏） |
| 触摸屏 | 绝对坐标 `X,Y` + Tip Switch | `SOURCE_TOUCHSCREEN` | 上面全部 + **手势** | — |
| 键盘 | HID 键码 | 键盘设备 | 打字、按键 | 中文（输入法层问题） |

**已验证**：鼠标拖拽从屏幕最下沿上滑，试了贴底起点、连续 5 个 MOVE 报告、加速滑，两次都没回桌面；换成触摸屏身份后**一次成功**。

结论：手势识别看的是事件来源（source），不是轨迹形状或速度。所以调滑动速度、多打 MOVE 报告都是无用功。

**顺带**：键盘 `ESC (0x29)` 鸿蒙不映射为「返回」；最简 HID Consumer `AC_HOME (0x0223)` 被系统忽略。这两条捷径都别再试。

---

## 2. HID 触摸屏描述符（已实机验证可用）

```
Usage Page (Digitizer 0x0D)
Usage (Touch Screen 0x04)
  Collection (Application)
    Usage (Finger 0x22)
      Collection (Logical)
        Usage (Tip Switch 0x42)   1 bit   → 手指是否按下
        Padding                  7 bits
        Usage (Contact ID 0x51)  8 bits
        Usage Page (Generic Desktop 0x01)
        Logical Minimum 0
        Logical Maximum 1320 (0x0528)   ← 屏幕宽
        Report Size 16, Count 1
        Usage (X 0x30)
        Logical Maximum 2232 (0x08B8)   ← 屏幕高
        Usage (Y 0x31)
```

报告 6 字节：`[tip(1bit)+pad7, contact_id, X_lo, X_hi, Y_lo, Y_hi]`

**关键设计**：把 Logical Maximum 直接设成屏幕真实像素尺寸，报告里的 X/Y 就是物理像素，**不需要任何换算**。

这一下甩掉了鼠标时代最麻烦的问题：本机 1 个 HID 相对单位 ≈ 6 个屏幕像素，且放大系数**按每次报告的速度**算（小位移放大倍数小得多），所以「把位移除以 6」是错的。当时靠「大步进 + 大步回退」保持速度一致才点准（`mouse_back4.py`）。换成绝对坐标后这些全部消失。

> 换手机/换分辨率时：改 `board/combo.py` 里 `_DESC` 的 `0x26, 0x28, 0x05`（1320 小端）和 `0x26, 0xB8, 0x08`（2232 小端）两处即可。当前是硬编码，见 `docs/STATUS.md` P3。

---

## 3. 强制重新枚举：所有脚本都踩过的坑

`usb.device.get().init()` 内部是 `active(False) → 配置 → active(True)`，中间断开只有**几微秒**，手机根本来不及察觉设备被拔掉，于是**一直沿用第一次枚举的解析方式**。

表现：板子自报 `is_open=True`、报告 `send_report()` 返回 `True`，但手机侧毫无反应（因为按旧身份解析）。第一次枚举成键盘后，后续所有鼠标/功能键脚本全部失效。

解法（已验证）：

```python
dev = usb.device.get()
dev.active(False)
time.sleep_ms(1500)          # 足够长的「拔线」时间，让手机真正重新枚举
dev.init(t, k, builtin_driver=False, ...)
```

代价：反复强制重枚举会把 CH343 驱动搞累，见第 10 条。

---

## 4. 复合设备：一次枚举挂两个 HID 接口

`usb/device/core.py` 的签名是 `init(self, *itfs, **kwargs)`，**明确支持多接口**：

```python
t = TouchScreen()
k = KeyboardInterface()
dev.init(t, k, builtin_driver=False,
         manufacturer_str="WorkBuddy", product_str="WB Combo", ...)
```

- 每个接口有**独立中断端点**（实测 touch 用 ep1、keyboard 用 ep2），`send_report()` 原样发字节流即可
- **不需要 Report ID 前缀**，也不用手拼复合描述符 —— 那条路字节级很容易写错，写错手机直接不认
- **手机侧行为已验证（2026-12-02）**：同一次枚举内触摸点开设置（UI 树断言「WLAN」等出现）+ 键盘 `taptype` 打字上屏；最终 7 步验收 PASS

理论上复合设备还能顺带缓解重枚举问题（一次枚举常驻），但被第 5 条挡住了。

---

## 5. mpremote 每次连接都会重置板内状态

> **12-03 更正**：这一条的推论「写进 `boot.py` 就能常驻」是错的，见第 18 条。
> 真正解法是保持一条常驻 raw REPL 会话，已在 `harmony_agent/repl.py` 实现。

实测：

```
mpremote connect COM9 exec "wb_persist_test = 20261201"
mpremote connect COM9 exec "print(wb_persist_test)"   → NameError
```

所以「一次 `init()` 常驻、后续命令复用」走不通。当前 `comboctl.py` 的做法是**每条命令都自带一次 init**（`_PREFIX` 拼接），身份固定不变。

要让设备真正常驻，得把初始化写进板内 `boot.py`（尚未做）。

---

## 6. HDC 无线调试会「静默掉线」

**已验证的三个坑**：

1. 无线调试会自行掉线（疑似锁屏触发），`hdc list targets` 里设备消失；`hdc tconn <ip:port>` 可立刻重连恢复
2. **掉线时 `snapshot_display` 仍返回 exit=0 但不生成文件**
3. **`file recv` 报 `[Fail]` 也返回 exit=0**

→ **绝不能只看返回码**。必须校验本地文件确实生成且大小 > 10KB。`shot.ps1` 的自愈逻辑：每次 `tconn` 重连 + 唯一远程文件名 + 校验本地文件 + 最多 3 次重试。

另一个坑：无线调试的 **IP 和端口每次开关都会变**（`192.168.1.101:46395` → `192.168.1.103:36689`），所以 `shot.ps1` / `verify.py` 都支持传 target。

---

## 7. Windows / PowerShell / Git Bash 特有坑

- **`hdc file recv` 必须在 PowerShell 里跑**。Git Bash 会把 `/data/local/tmp/x.json` 做 MSYS 路径转换拼歪，加 `MSYS_NO_PATHCONV=1` 也不行，还会触发安全策略拦截。导出布局、拉文件一律用 PowerShell。
- **`shot.ps1` 的注释必须是纯 ASCII**。原来的中文注释让 Windows PowerShell 5.1 读 UTF-8 时乱码，把 `param` 块整体吞掉（报错行号偏移正好等于被吃掉的注释行数）。改成 ASCII 注释 + 加 `-Target` 参数后正常。
- Windows bat 脚本必须 **CRLF + ASCII**，见另一块板的经验（LF 会让 `chcp 65001` 被拆成 `chcp` / `01`）。

---

## 8. UI 控件树：`dumpLayout` 的坐标是「内容坐标」

```bash
hdc -t <target> shell "uitest dumpLayout -p /data/local/tmp/x.json"
hdc -t <target> file recv /data/local/tmp/x.json <local>
```

- 能拿到每个节点的 `bounds="[x0,y0][x1,y1]"`、`text`、`description`、`checked`、`focused`、`clickable`
- **页面滚动后，bounds 与屏幕实际位置有偏移** → 点滚动列表里的开关连续失手两次。固定元素不受影响（顶部返回箭头 `[48,150][168,270]`，中心 (108,210)）
- 桌面图标不标记 `clickable`，但可从带文字的 Text 节点 bounds 反推图标中心
- `uitest` 还提供 `uiInput text` / `uiInput swipe` / `uiInput keyEvent` / `uiInput doubleClick`，可作**对照实验**（区分「设备不行」和「系统状态不行」）

**验证原则（作者要求）**：不能只判断「画面动了」，要读 UI 树里的文本内容做断言。`verify.py` 就是干这个的。

---

## 9. 中文输入与输入法（部分结论已被第 15 条推翻——见更正）

> **2026-12-02 更正**：本条写于 12-01，当时认为中文打不出来。第 15 条已实机打通拼音路线，「中文打不出来」作废；以下关于输入法吞字符的机制分析仍然成立。

- HID 键盘只能发 ASCII 键码（中文路线见第 14/15 条）
- 实测发 `ESP321531` 被中文输入法吞成 `p3253`、`wbcombo` 组合成「我不聪明博」—— 这是**输入法层**问题（拼音模式拦截所有按键），与设备身份无关
- 「显示指针位置」叠加层只统计**手指触摸**，不跟踪鼠标；硬件鼠标光标层 HDC 截图拍不到（用户肉眼能看到一闪而过的指针）

---

## 10. CH343 驱动软卡死

连续多次强制 USB 重枚举后，`mpremote` / `esptool` 报「连到系统上的设备没有发挥作用」（error 31），设备管理器里状态却是 OK、无问题码，软件 `Disable-PnpDevice` / `Enable-PnpDevice` 救不回来。

**唯一解法：物理拔插 COM 口那根 USB 线**（连手机的原生 USB 口不要动）。

---

## 11. 锁屏 / AOD 态下 USB HID 被挂起（已复核钉死）

`combo.diag()` 同时探测两个端点：

```
0  TOUCH: True   0ms     | KBD: True   0ms
1  TOUCH: False  1500ms busy=True | KBD: False 1500ms busy=True
2  TOUCH: False  1500ms busy=True | KBD: False 1500ms busy=True
```

**2026-12-02 复核**：亮屏解锁态同样跑 `diag`，两个端点全部 `send=True elapsed=0ms` —— 挂起**只在锁屏/AOD 态发生**，结论钉死：手机在锁屏态停止轮询 USB 中断端点，报告提交成功但没人取走。

- 这解释了之前 `home` / `unlock` / 双击全部「没反应」的真正原因：**报告根本没送到手机**，而不是手势方向不对或锁屏屏蔽外接 HID
- 连手机自身的 `uitest uiInput swipe` / `doubleClick` / `keyEvent Power` 也唤不出密码盘，说明当时卡在 AOD 显示层
- 实操含义：**遇到"没反应"先跑 `comboctl.py diag`**，busy=True 就是手机没在收，别浪费时间去调手势参数

用户提供的解锁提示（尚未真正测过）：**双击点亮屏幕 → 若不行再补一次上滑 → 应能看到密码输入框**。

---

## 14. USB 重枚举会清空输入法的拼音组合区（中文输入的关键坑）

现象：`type fuhe` 后隔一条命令再 `type 3`，屏幕上出现的是数字「3」而不是选词——拼音串没了。昨天搜索框里 `wbcombo2026` 丢 `202`（误判为丢键）其实是同一件事：**每次 comboctl 调用都重新枚举 USB，这一下把 IME 的未上屏拼音组合区清空了**，后续数字就成了普通字符直接上屏。

**解法（已验证）**：拼音 + 选词数字放**同一次 type 调用**：

```
python comboctl.py type fuhe3     # 输入拼音 fuhe 后立刻选候选 3「复合」
```

逐词循环即可打出整句。已验证映射：`fuhe3`=复合、`shebei1`=设备、`shiyan1`=实验、`chenggong1`=成功。

---

## 15. 中文输入的完整路线：拼音驱动，无需剪贴板（已实机打通）

推翻第 9 条里「中文打不出来」的悲观结论：拼音输入法就在那儿，**ESP32 键盘可以直接驱动它**——发拼音字母，IME 组合出汉字候选，紧跟数字选词。整个「复合设备实验成功」八个字就是这么打出来的，最终用 `verify.py` 做 UI 树内容级断言 PASS。

限制：纯 ASCII 输入会被拼音模式吃掉（`wbcombo` 被组合成「我不聪明博」）；要原样 ASCII 需切英文模式（IME 中/英切换键或 Shift，未验证）。

---

## 16. 物理连接层的秒判探针：`probe_host.py`

症状：所有 `is_open=False`、无任何 USB 反应。用 core.py 的 `_reset_cb` / `_control_xfer_cb` 钩子计数：

```
reset=2 ctrl=5 open=1   ← 正常：手机 1 秒内看见并配置设备
reset=0 ctrl=0 open=0   ← 手机根本没看见板子 = 物理层问题（线/口）
```

2026-12-02 实战：一次「完全没反应」60 秒探针全零 → 判定为**线接触不良**，重插后 1 秒恢复。遇到 USB 异常先跑它，别改代码。

---

## 17. 桌面图标的点击坐标

- 图标节点不带 `clickable` 标记；点**容器中心**（图标+label 整体 bounds 的中心）才可靠
- 点 label 上方或容器边缘会没反应（华为应用文件夹实测：点 (520,430) 无效，点容器中心 (505,354) 成功打开）
- 鸿蒙备忘录入口示例：桌面翻页 → 「华为应用」文件夹 (505,354) → 备忘录图标 (660,730) → 新建按钮 createNote (660,1986)

---

## 12. 纠错记录：白色圆环

`touch-home.jpeg` 屏幕下方的白色圆环曾被误判为「显示触摸操作」画出的触摸轨迹，进而当成 `SOURCE_TOUCHSCREEN` 的佐证。

**作者纠正：那是鸿蒙新版的 AI 助手入口。**

回桌面成功的判据只有**界面状态变化**（壁纸、天气卡片、Dock、应用图标出现，开发者选项页消失），与圆环无关。以后只拿界面状态变化当判据，不拿「看起来像轨迹的东西」当证据。

---

## 13. 硬件 / 固件基础

- ESP32-S3-N16R8：16MB Flash（Boya 0x68/0x4018, QIO）、8MB Octal PSRAM、rev v0.2、双核 240MHz
- **八线 PSRAM 必须刷 `ESP32_GENERIC_S3-SPIRAM_OCT` 变体**，普通 S3 固件起不来
- MicroPython 默认**完全不启用**原生 USB：`USBDevice().active()=False`、`builtin_driver=BUILTIN_NONE`、`desc_cfg` 长度 0。所以手机端一开始毫无反应是正常的
- 需要 micropython-lib 的 `usb-device` / `usb-device-hid` / `usb-device-keyboard` / `usb-device-mouse`；官方包**没有**顶层 `usb/__init__.py`，需自建空文件
- 双口分工是整套方案的基础：改 USB 设备身份不会让 COM 口失联
- `mpremote run` 会软复位并清空 runtime USB 接口；常驻要写进 `boot.py`

---

## 14. 锁屏 AOD 探测校正（12-03）

- **AOD 态 USB 并没有挂起**：发出触摸报告后等 250ms 再查，
  `busy_after_250ms=False`，主机正常取走报告。昨天「首帧后 busy=True」
  是发完瞬间就查的假象。锁屏操作失败的根因不是端点堵塞。
- **真正的坑是观察速度**：锁屏/AOD 会在几秒内超时回到熄屏显示。
  分步发指令（每次重枚举数秒）+ 截图（HDC 建连数秒）会把中间状态
  「密码盘已出现」错过，截图永远是暗屏，容易误判成手势无效。
- 用户肉眼观测到密码盘出现过，证实手势链路上滑有效，但没等输密码就超时。
- **方法论**：锁屏链路的验证必须「一次调用跑到底，终点落在稳定状态」
  （解锁成功 = 桌面，不会超时），而不是中途截图取证。
- `uitest uiInput keyEvent Enter` 在鸿蒙上**不是合法参数**，
  keyEvent 只接受 `keyID/Back/Home/Power`，回车要用 `keyEvent 66`
  或板端 HID 键盘的 ENTER。

## 15. HDC 文本直注：中文输入的最优解（12-03）

- `uitest uiInput text "<文本>"` 在**当前焦点**直接注入，中文/英文/数字/
  符号混合一次成功，实测 `复合设备V2 mixed-OK 2026` 内容级断言 PASS。
- 对比 HID 拼音路线：需要 `pinyin+候选数字` 同一次枚举、逐词输入、
  纯 ASCII 还会被 IME 吃掉。HDC 通道没有这些限制，应作为日常输入首选；
  HID 键盘保留给「不依赖调试通道」的场景。

---

## 18. mpremote 每次连接都会软复位：boot.py 不能解决重枚举（12-03 复核）

实测（同一块板、同一个 COM9，两次独立进程）：

```
mpremote connect COM9 exec "wb_probe = 4242; print('set', wb_probe)"   → set 4242
mpremote connect COM9 exec "print('get', wb_probe)"                    → NameError: name 'wb_probe' isn't defined
```

结论：**每个 mpremote 进程都是一次新会话，板内全局变量不跨连接**。因此：

- 第 5 条的「把初始化写进 `boot.py` 就能常驻、避免重枚举」**不成立**：`boot.py` 只在真正上电/软复位时执行，
  之后每次 `mpremote connect` 又会复位一次，`combo._t` 每次都是 `None`，于是仍然每条命令重枚举一步。
- 真正解法是**保持一条不关的 raw REPL 会话**（`harmony_agent/repl.py`，自实现 MicroPython raw REPL 协议，
  只用 pyserial）。设备只枚举一次，后续命令都在同一个解释器里跑。
  实测每条命令往返 **2.4s → 0.015s**，并且第 14 条的 IME 拼音组合区不再被清空（同一次会话里可以分多条命令输入）。
- `boot.py` 仍保留，但作用变了：只对「板子单独上电、主机不参与」的场景有意义（插上手机即成为 HID 设备）。
- 副作用：常驻会话会占住串口，部署（`mpremote fs cp`）和其它占用同一 COM 的程序需要先释放。
