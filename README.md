# esp32-harmony-agent

**用 ESP32-S3 伪装成 USB HID 设备，物理操控鸿蒙手机；用 HDC 无线截图当「眼睛」，形成「看见 → 判断 → 动手 → 再看见」的闭环。**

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

## 目录

```
README.md            本文件
.gitignore           排除截图 / 布局 / 固件 / 大二进制（含隐私，不入库）
docs/
  STATUS.md          当前状态、里程碑时间线、当前卡点、下一步
  FINDINGS.md        技术结论与踩坑全记录（本项目最值钱的部分）
  SETUP.md           环境搭建与接线
board/               烧进 / 拷进 ESP32 的内容
  combo.py           复合 HID 设备模块（触摸屏 + 键盘）
  lib/usb/device/    MicroPython USB HID 库
host/                PC 侧工具（下指令、抓屏、断言）
experiments/         历史实验脚本，WIP，仅供追溯
```

---

## 已知限制（诚实说明）

1. **锁屏 / AOD 态下 USB HID 被挂起**。已复核钉死：亮屏态两个中断端点 `send=True elapsed=0ms` 完全不堵；锁屏/AOD 态「第一帧后 `busy=True` 全堵死」——手机停止轮询端点。实操口诀：遇到「没反应」先跑 `python host/comboctl.py diag`，busy=True 就是手机没收，别调手势参数。锁屏下先用 HDC `keyEvent Power` 唤醒（环境准备）。
2. **每次命令都会重新枚举 USB**（mpremote 连接会重置板内状态），这会清空输入法的拼音组合区——所以拼音和选词数字必须同一次调用（见上）。根治方案是写进板内 `boot.py` 常驻，尚未做。
3. **纯 ASCII 会被拼音模式吃掉**（`wbcombo` → 「我不聪明博」）。要原样 ASCII 需切输入法英文模式（未验证）。
4. `dumpLayout` 坐标在页面滚动后有偏移；桌面图标要点**容器中心**。
5. 一次性丢键监控已加入 `combo.type_text`（`failed:` 字样），但 HID 报告层没有重传机制。

详见 `docs/STATUS.md` 与 `docs/FINDINGS.md`（17 条实机结论）。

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
