# host/ — PC 侧工具

| 文件 | 作用 |
|---|---|
| `comboctl.py` | 复合设备（触摸 + 键盘）驱动程序，`tap/home/type/key/paste/notify/diag` |
| `touchctl.py` | 单接口纯触摸驱动（**已实机验证可用**，最稳的一版） |
| `shot.ps1` | HDC 无线抓屏，带掉线自愈与文件校验 |
| `verify.py` | 拉 `uitest dumpLayout`，对 UI 树做**内容级断言** |
| `hdc_text.py` | **任意文本直注**（中文/英文/混合），带自动重连与可选断言；日常输入首选 |
| `env.example.ps1` | 环境变量样例，复制后改成自己的路径 |

## 配置

所有工具都支持环境变量，默认值是作者本机环境：

| 变量 | 含义 |
|---|---|
| `WB_PYTHON` | 装了 mpremote 的 python.exe |
| `WB_COM` | 板子串口号（如 `COM9`） |
| `WB_HDC` | `hdc.exe` 路径 |
| `WB_TARGET` | 手机无线调试 `ip:port`（**每次开关都会变**） |
| `WB_OUT` | 截图默认输出路径 |
| `WB_TMP` | 生成的临时 MicroPython 脚本路径 |
| `WB_VERIFY_JSON` | `verify.py` 拉取的布局文件落地路径 |

详见 `docs/SETUP.md` 与 `env.example.ps1`。

## 建议排障顺序

```bash
python comboctl.py diag     # 先看端点是不是 busy 堵死（锁屏/AOD 态常见）
powershell -File shot.ps1   # 再确认「眼睛」在线
python touchctl.py tap 108 210   # 用最稳的单接口版确认「手」在线
python verify.py "全部备忘"      # 最后做内容级断言
```
