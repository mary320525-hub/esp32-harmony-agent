# 实机截图证据

以下截图均来自实机（HarmonyOS NEXT 手机 + ESP32-S3 复合 HID），
已剔除锁屏通知、联系人、号码等个人信息。

| 文件 | 证明什么 |
|---|---|
| `FINAL-7steps-pass.jpeg` | 7 步严格验收最终态：备忘录中完整出现「复合设备实验成功」。判据是 `verify.py` 的 UI 树内容级断言，不只是画面变化 |
| `note-fuhe3.jpeg` | 中文输入中间态：拼音 `fuhe` + 候选数字 `3` 在**同一次 USB 枚举**内输入，上屏「复合」。分开调用会重枚举、清空 IME 组合区 |
| `pointer-after.jpeg` | 触摸指针调试叠加层（顶部红色条显示 P/dX/dY），证明上报的是 `SOURCE_TOUCHSCREEN` 坐标而非鼠标指针 |

> 注：12-03 新增的 HDC 文本直注通道（`host/hdc_text.py`）实测混合文本
> `复合设备V2 mixed-OK 2026` 内容级断言 PASS，详见 `docs/STATUS.md`。
