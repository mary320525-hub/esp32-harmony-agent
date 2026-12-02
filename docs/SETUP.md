# 环境搭建与接线

## 1. 硬件

| 部件 | 说明 |
|---|---|
| ESP32-S3-N16R8 开发板 | 16MB Flash / 8MB Octal PSRAM / rev v0.2 |
| 鸿蒙 7 手机 | 屏幕 1320×2232，需开发者模式 + USB 调试 + 无线调试 |
| Windows PC | Python（esptool + mpremote）、`hdc.exe` |
| 两根 USB 线 | 一根接 COM 口到 PC，一根接原生 USB 口到手机 |

### 接线（关键）

```
PC  ──USB线──▶ 板子 COM 口（CH343，PC 上通常是 COM9）
手机 ──USB线──▶ 板子标 "USB" 的口（乐鑫原生 USB, 303A:1001）
手机 ──Wi-Fi──▶ PC（无线调试，HDC 截图）
```

- COM 口 = 我给板子下指令 / MicroPython REPL 的通道
- 原生 USB 口 = 板子伪装成 HID 设备插在手机上的通道
- **两者独立**，反复改 USB 身份不会让板子失联

用 `Get-CimInstance Win32_SerialPort` 确认串口号；用 `Get-PnpDevice | Where-Object { $_.DeviceID -match '303A|1A86' }` 确认两个设备都在。

---

## 2. 板子固件

刷 MicroPython v1.29.0 **`ESP32_GENERIC_S3-SPIRAM_OCT`**（八线 PSRAM 必须 OCT 变体），烧到 `0x0`，先 `erase-flash`。

```powershell
esptool -p COM9 -c esp32s3 erase-flash
esptool -p COM9 -c esp32s3 write-flash 0x0 ESP32_GENERIC_S3-SPIRAM_OCT-*.bin
```

> 刷之前建议整片备份：
> `esptool -p COM9 -c esp32s3 read-flash 0 0x1000000 backup.bin`

### 拷入 USB HID 库

把 `board/lib/usb/device/` 整个目录推到板内 `:lib/usb/device/`，并确保板内存在空的 `lib/usb/__init__.py`（官方包不含这个文件）：

```bash
python -m mpremote connect COM9 fs cp board/combo.py :combo.py
python -m mpremote connect COM9 fs cp -r board/lib/usb :lib/usb
```

库文件说明见 `board/README.md`。

---

## 3. 手机侧

1. 设置 → 关于手机 → 连点版本号开启开发者模式
2. 开发者选项 → 打开 **USB 调试** 与 **无线调试**
3. 记下无线调试页面显示的 `IP:端口`
4. 测试连接：

```powershell
& "path\to\hdc.exe" tconn 192.168.1.103:36689
& "path\to\hdc.exe" list targets
```

> **无线调试的 IP 和端口每次开关都会变**。本项目实测从 `192.168.1.101:46395` 变成 `192.168.1.103:36689`。变了就传给 `-Target` / `WB_TARGET`。

`hdc.exe` 来自华为官方工具链，作者本机用的是「小白调试助手」内置版本（`E:\Tools\HapInstaller\...\assets\windows\hdc.exe`，华为签名）。HoKit 完整安装包体积大且容易下载失败，不是必需。

---

## 4. PC 侧配置（环境变量）

所有脚本默认值对应作者本机，可用环境变量覆盖，**不用改代码**：

| 变量 | 含义 | 默认值 |
|---|---|---|
| `WB_PYTHON` | 装了 mpremote 的 python.exe | `E:\Projects\esptool-env\Scripts\python.exe` |
| `WB_COM` | 板子串口号 | `COM9` |
| `WB_HDC` | hdc.exe 路径 | `E:\Tools\HapInstaller\...\hdc.exe` |
| `WB_TARGET` | 手机无线调试地址 | `192.168.1.103:36689` |
| `WB_OUT` | 截图默认输出路径 | `screen.jpeg` |
| `WB_TMP` | 临时脚本目录 | 系统临时目录 |

PowerShell 示例：

```powershell
$env:WB_TARGET = "192.168.1.103:36689"
$env:WB_HDC    = "E:\Tools\...\hdc.exe"
powershell -File host/shot.ps1 -Out screen.jpeg
python host/verify.py "全部备忘"
```

---

## 5. 常用命令

```bash
# 触摸（单接口，已实机验证）
python host/touchctl.py home
python host/touchctl.py tap 108 210
python host/touchctl.py swipe 660 2210 660 750
python host/touchctl.py notify

# 复合设备（触摸 + 键盘）
python host/comboctl.py init                      # 只看两接口是否 is_open
python host/comboctl.py tap 108 210
python host/comboctl.py type COMBO-OK-2026       # 仅 ASCII
python host/comboctl.py key LEFT 3
python host/comboctl.py paste                     # Ctrl+V
python host/comboctl.py diag                      # 端点是否堵住（排障首选）
python host/comboctl.py home

# 抓屏（PowerShell）
powershell -File host/shot.ps1 -Out screen.jpeg -Target 192.168.1.103:36689

# 内容级断言
python host/verify.py "全部备忘" "hello123"
python host/verify.py --dump                     # 打印全部文本节点
```

---

## 6. 故障速查

| 现象 | 原因 / 处理 |
|---|---|
| `is_open=True` 但手机没反应 | 手机没重新枚举 → 脚本里的 `active(False) + sleep_ms(1500)` 不能省 |
| `mpremote` 报「设备没有发挥作用」(error 31) | CH343 驱动软卡死 → **物理拔插 COM 线**，软件禁用/启用无效 |
| 抓屏返回 0 但没有文件 | 无线调试静默掉线 → 用 `shot.ps1`（自愈），不要直接调 hdc |
| `file recv` 路径报错 | 在 **PowerShell** 跑，别用 Git Bash |
| `shot.ps1` 报 param 语法错 | 注释必须用纯 ASCII（PowerShell 5.1 读 UTF-8 中文注释会错位） |
| 点列表里的开关点不中 | `dumpLayout` bounds 是内容坐标，页面滚动后有偏移；先点固定元素验证 |
| 报告 `busy=True` 全堵住 | 手机锁屏/AOD 态停止轮询 USB 端点 → 先让屏幕亮起来、解锁 |
| 中文打不出来 | HID 键盘只发 ASCII 键码；走剪贴板或 HDC 文本通道 |
| 鼠标拖拽回不了桌面 | 事件来源不对，用触摸屏身份 |

---

## 7. 另一块板（不在本仓库范围）

作者另有一块微雪 ESP32-S3-LCD-1.54（小智固件），做过 16MB 全片备份、分区解析、桌面 bat 双向切换出厂/天气固件。相关资产在 `E:\Projects\esp32s3-flash\`，与本项目无关，未纳入本仓库。
