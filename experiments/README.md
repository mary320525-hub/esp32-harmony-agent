# experiments/ — 历史实验脚本（WIP，仅供追溯）

这里是整个调试过程留下的**中间脚本**，不是可复用 API。保留它们是为了记录「为什么这么做」以及「哪些路走不通」。生产请用 `host/` 与 `board/`。

> 这些脚本里的路径、串口号、无线地址多为硬编码，且很多只在当时那个界面状态下有效。

## 成功 / 关键节点

| 脚本 | 意义 |
|---|---|
| `test_mouse.py` | 鼠标 HID 首次枚举成功（`is_open=True`） |
| `test_keyboard.py` | 键盘实机打出 `hello123`，手机回发 LED report |
| `mouse_diag.py` | 证明 HID 报告 12/12 `ret=True`，链路本身没问题 |
| `mouse_demo.py` | 大幅方形移动，让用户肉眼看到「一闪而过的指针」 |
| `mouse_tap_back2.py` | 首次强制重枚举后点击**生效**（误点「图片」按钮，弹出菜单） |
| `mouse_back4.py` | **成功版**：大步进 + 大步回退，点中返回箭头，编辑页 → 列表页 |
| `touch_tap.py` | 触摸屏身份首次点击生效，绝对坐标 1:1 |
| `touch_swipe_home.py` | **决定性**：从底部上滑，回到手机桌面 |

## 失败 / 已排除（别再重试）

| 脚本 | 结论 |
|---|---|
| `mouse_tap_back.py` | 没强制重枚举，手机沿用旧身份 → 点击无效 |
| `mouse_back3.py` | 把位移按 1/6 缩小后落到左上角（鼠标加速非线性） |
| `mouse_swipe_home.py` / `2` | 鼠标拖拽上滑回桌面失败 → **SOURCE_MOUSE 不进手势识别** |
| `kbd_home.py` / `2` | ESC 鸿蒙不映射为「返回」 |
| `kbd_consumer_home.py` | HID Consumer `AC_HOME` 被系统忽略 |
| `mouse_click.py` | 写好但未执行 |
| `mouse_sweep.py` / `mouse_hold.py` | 指针观察用，无结论 |

`send_text.ps1` 是早期 PC 侧发文本的尝试，后来改走板内 HID 键盘。

## 与当前版本的关系

- 单接口触摸的成品是 `host/touchctl.py`
- 复合设备（触摸 + 键盘）的成品是 `board/combo.py` + `host/comboctl.py`
- 本目录不含上述三个文件，也不含自动生成的 `_touch_action.py` / `_type_tmp.py`

## 关键背景

当时手机停在「备忘录」应用，屏幕 1320×2232，`dumpLayout` 给出返回箭头 `[48,150][168,270]`、`getPicture` `[600,1191][708,1299]`。鼠标时代靠这两个坐标算出「1 个 HID 单位 ≈ 6 像素且随速度变化」，触摸屏时代直接不用算了。完整推理见 `docs/FINDINGS.md`。
