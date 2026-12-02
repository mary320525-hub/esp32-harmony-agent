# board/ — 烧进 / 拷进 ESP32 的内容

这些文件运行在板子的 MicroPython 里，不是 PC 脚本。

## 文件

| 文件 | 作用 |
|---|---|
| `combo.py` | **复合 HID 设备模块**：一次枚举挂 `TouchScreen` + `KeyboardInterface` 两个接口。板内路径 `:combo.py` |
| `lib/usb/device/core.py` | USB 设备栈，`init(*itfs)` 支持多接口 |
| `lib/usb/device/hid.py` | `HIDInterface` 基类、`send_report` |
| `lib/usb/device/keyboard.py` | `KeyboardInterface` / `KeyCode` |
| `lib/usb/device/mouse.py` | `MouseInterface`（早期鼠标方案，保留供追溯） |
| `lib/usb/device/__init__.py` | 包标记 |
| `lib/usb/__init__.py` | **空的包标记，必须自建** —— micropython-lib 官方包不含这个文件 |

`lib/usb/device/` 来自 [micropython-lib](https://github.com/micropython/micropython-lib)（MIT）。

## 部署

```bash
python -m mpremote connect COM9 fs cp board/combo.py :combo.py
python -m mpremote connect COM9 fs cp -r board/lib/usb :lib/usb
```

部署后可用 `host/comboctl.py init` 检查两个接口是否 `is_open=True`。

## 关键实现说明

### 触摸屏描述符

`combo.py` 的 `_DESC` 是 Digitizer / Touch Screen 描述符，Logical Maximum **直接设成屏幕真实像素 1320×2232**，所以 `report(tip, x, y)` 里的 x/y 就是物理像素，无需任何换算。

报告 6 字节：

```
[tip(1bit)+pad7, contact_id, X_lo, X_hi, Y_lo, Y_hi]
```

**换分辨率时改这两处**（小端）：
- `0x26, 0x28, 0x05` → 1320（宽）
- `0x26, 0xB8, 0x08` → 2232（高）

当前是硬编码，参数化见 `docs/STATUS.md` P3。

### 为什么必须强制断开 1500ms

`init()` 内部 `active(False) → config → active(True)` 只断开几微秒，手机察觉不到，会一直沿用第一次枚举的身份。所以 `combo.init()` / `touchctl.py` 的 `connect()` 都先 `dev.active(False)` + `time.sleep_ms(1500)` 再 `dev.init(...)`。

### mpremote 每次连接会重置板内状态

板内全局变量跨 `mpremote connect` 不保留（实测），所以「一次 init 常驻」目前做不到，`comboctl.py` 每条命令自带一次 init。要真正常驻需写进 `boot.py`（未做）。

### 双接口无需 Report ID

`core.py` 给每个接口分配独立中断端点（实测 touch=ep1、keyboard=ep2），`send_report()` 原样发字节流即可，不用手拼复合描述符或加 Report ID 前缀。
