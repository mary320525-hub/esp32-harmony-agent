# 项目状态 / 验收标准 / 下一步

最后更新：2026-12-03

## 一句话现状

**✅ 复合设备严格验收全部通过（2026-12-02）**：ESP32 以「触摸屏 + 键盘」复合 HID 身份，完成了从任意界面回桌面 → 翻页找应用 → 打开备忘录 → 新建 → 用拼音输入法打出中文「复合设备实验成功」的完整流程，**每一步用 UI 控件树做内容级断言**。

---

## 里程碑时间线

| 日期 | 事件 | 判据 |
|---|---|---|
| 11-30 | USB HID 鼠标枚举成功 | 板侧 `is_open=True`，报告 12/12 发送成功，用户肉眼看到「一闪而过的指针」 |
| 11-30 | USB HID 键盘实机打通 | 手机备忘录出现 `hello123`；手机回发 `HOST sent keyboard LED report: 0` |
| 11-30 | HDC 无线截图打通 | `snapshot_display` + `file recv`，1320×2232 JPEG；`shot.ps1` 掉线自愈 |
| 11-30 | 找到「点击全无效」的根因 | `init()` 内部断开只有几微秒，手机不重新枚举 → 强制断开 1500ms 后点击生效 |
| 11-30 | 鼠标点击闭环成立 | `mouse_back4.py` 点中返回箭头，编辑页 → 列表页，HDC 截图确认 |
| 11-30 | 回桌面受阻 | 鼠标拖拽两次无效；ESC、AC_HOME 均被忽略 → 判定为事件来源问题 |
| 12-01 | **换成触摸屏身份** | `touch_tap.py` 点 (108,210) 生效；`touch_swipe_home.py` 底部上滑**回到桌面** |
| 12-01 | 封装通用工具 | `touchctl.py`：home / tap / swipe / notify |
| 12-01 | 复合设备成型 | `combo.py` 一次 `dev.init(touch, keyboard)`，板侧两接口 `is_open=True` |
| 12-01 | 发现锁屏态 USB 挂起 | `diag()`：两端点第一帧成功、之后 `busy=True` 全堵死 |
| 12-01 | 纠错 | 屏幕下方白色圆环是**鸿蒙新版 AI 助手入口**，不是触摸轨迹，不能当证据 |
| 12-02 | P0 复核成立 | 亮屏解锁态两端点 `send=True elapsed=0ms` 完全不堵；挂起只发生在锁屏/AOD 态 |
| 12-02 | 物理层探针 | `probe_host.py`（reset/控制请求计数）定位一次「手机看不见板子」= 线接触不良 |
| 12-02 | 触摸+键盘双断言 | 点开设置后 UI 树出现「WLAN/星闪和蓝牙」；同一枚举内 `taptype` 打字上屏 |
| 12-02 | 中文输入打通 | 拼音+选词数字**同一次调用**（`type fuhe3`）逐词上屏，无需剪贴板 |
| 12-02 | **7 步验收 100% 通过** | 最终断言 `verify.py "复合设备实验成功"` PASS，UI 树存在完整文本节点 |

### 关键截图证据（本地保留，不入库）

| 文件 | 证明什么 |
|---|---|
| `touch-home.jpeg` | 底部上滑回桌面成功：壁纸、天气卡片、Dock、应用图标出现，开发者选项页消失 |
| `touch-tap.jpeg` | 触摸屏绝对坐标点击生效，开发者选项 → 设置搜索页 |
| `back4.jpeg` | 鼠标点中返回箭头，备忘录编辑页 → 列表页 |
| `tap-back2.jpeg` | 误点「图片」按钮，弹出拍照/选择图片菜单 |

路径：`E:\Projects\harmony-hokit\`。**判据只用界面状态变化**，不拿看起来像轨迹的东西当证据。

---

## 作者定的验收标准（严格版）

不认「画面动了就算成功」。要求跑通一条完整流程，并用 UI 控件树做**内容级断言**：

1. 从任意界面回到主界面（上滑手势）
2. 左右滑动翻页，找到「备忘录」
3. 点开备忘录
4. 点 `+` 新建一条
5. 调整光标到正文位置
6. 输入 **「复合设备实验成功」**
7. 用 `uitest dumpLayout` 导出控件树，`verify.py` 断言该文本节点真实存在

> 这条流程**已于 2026-12-02 全部跑通**，逐步判据：

| 步骤 | 实际路径 | 断言 |
|---|---|---|
| 1 回主界面 | 从壁纸设置页 `comboctl home` 上滑回桌面 | UI 树出现「设置」✅ |
| 2 翻页找备忘录 | 负一屏/两页桌面/工具文件夹均无 → 在**华为应用文件夹**找到 | UI 树出现「备忘录」✅ |
| 3 打开备忘录 | `tap` 点图标 | 「备忘」「全部备忘」✅ |
| 4 新建 | 点 `createNote` 按钮 (660,1986) | 编辑器「默认」「今天 10:42」✅ |
| 5-6 输入 | 拼音逐词：`fuhe3` `shebei1` `shiyan1` `chenggong1` | 正文逐词上屏 ✅ |
| 7 内容断言 | `verify.py "复合设备实验成功"` | **PASS**，节点 [0,600][1272,1834] ✅ |

`verify.py` 用法：`python host/verify.py "复合设备实验成功"`，拉 `dumpLayout`、遍历 text/description 节点断言，退出码 0 = 全部命中。

---

## 当前卡点（按优先级）

### P0 — 锁屏 / AOD 态 USB HID 挂起（已复核，结论钉死）

亮屏态两端点 `send=True elapsed=0ms`；锁屏/AOD 态第一帧后全 `busy=True` —— **手机在锁屏态停止轮询 USB 中断端点**。这不是设备或代码问题，是主机侧行为。

- **待验证**：用户提示「双击点亮屏幕，再补一次上滑可唤出密码盘」。屏幕点亮后主机恢复轮询，HID 就能用。
- **可能出路**：`boot.py` 常驻设备避免重枚举；或先用 HDC `keyEvent Power` 唤醒（环境准备）。

### P1 — ✅ 已解决：复合设备行为验证（2026-12-02）

亮屏态同一次枚举内：触摸 `tap` 点开设置（UI 树断言）+ 键盘 `type` 上屏（`taptype` 一体命令），两接口都活。

### P2 — ✅ 已解决：中文输入（2026-12-02）

**拼音输入法路线**：`comboctl.py type fuhe3` = 输拼音后紧跟选词数字，一次调用完成。原因见 FINDINGS #14：**每次调用重枚举 USB 会清空 IME 拼音组合区**，所以拼音和选词必须在同一次输入里。
已验证映射：`fuhe3`=复合 `shebei1`=设备 `shiyan1`=实验 `chenggong1`=成功。
剪贴板路线（Ctrl+V）不再必要，留作备选。

### P3 — 坐标与稳定性

- `dumpLayout` 的 bounds 是**内容坐标**，页面滚动后与屏幕实际位置有偏移 → 点滚动列表失手两次。优先点固定元素（顶部返回箭头 `[48,150][168,270]`）；桌面图标要**点容器中心**（图标+label 整体 bounds），点 label 上方或边缘会没反应。
- 反复强制 USB 重枚举会把 CH343 驱动搞成 error 31，需物理拔插 COM 线；重枚举间隔太久（连续拔插）也会掉——今天一次「手机看不见板子」是**线接触不良**，`probe_host.py` 秒判。
- mpremote 每次连接重置板内状态（全局变量跨连接丢失），「常驻」需写进 `boot.py`（未做）。

---

## 下一步（建议顺序）

1. 锁屏 AOD 态唤醒链路：把「点亮 → 上滑 → PIN → 回车」压进同一次板端调用，
   终点直接落在桌面再断言（中间截图/重枚举会让锁屏超时回到 AOD）
2. `boot.py` 常驻复合设备，避免每次命令重枚举（也是 COM9 error 31 的根治）
3. 纯 ASCII 输入：点 IME 中/英切换后 `type` 原样上屏（未验证）
4. 进阶：视觉反馈闭环自动化（截图 → 判断坐标 → 触摸 → 断言），滚动列表坐标校正

---

## 12-03 新增：HDC 文本直注通道（已实测可用）

`host/hdc_text.py`：走 `uitest uiInput text`，在**当前焦点**直接注入任意文本，
不需要拼音 IME、不需要逐字敲键、不挑输入法。

**实测**：HID 触摸新建备忘录后，HDC 一次注入
`复合设备V2 mixed-OK 2026`（中文 + 英文 + 数字 + 连字符混合），
`verify.py` 控件树断言 **PASS**，文本完整落在编辑器内 `[0,606][1272,1833]`。

用法：

```bash
python hdc_text.py "复合设备实验成功" --verify "复合设备实验成功"
python hdc_text.py "hello 世界" --xy 654 403   # 先点坐标再输入
```

无线调试会静默掉线，工具每次调用都先 `tconn` 重连。

---

## 已排除的路线（别再试）

| 路线 | 结论 |
|---|---|
| AirPlay / 投屏到 ESP32 | 鸿蒙无 AirPlay；Cast+ / Miracast 依赖 Wi-Fi Direct，ESP-IDF 不支持；华为私有协议不可复制 |
| 手机「无线投屏」发现电脑 | 实测搜不到，放弃 |
| 鼠标拖拽做系统导航手势 | SOURCE_MOUSE 不进手势识别，换参数无解 |
| 键盘 ESC 当「返回」 | 鸿蒙不映射 |
| HID Consumer `AC_HOME` | 系统忽略 |
| 鸿蒙端 App 读屏 | 需 DevEco + 签名，成本过高 |
| `hidumper -s 3013` 列输入设备 | 只回媒体监控统计，不给设备清单，改走行为断言 |

## 发布记录

| 日期 | 事件 |
|---|---|
| 12-02 | 项目发布至 GitHub 公开仓库，作者签名与 LICENSE 均为 mary320525-hub |

---

## 12-03 下午：agent 层落地（`harmony_agent`）

### 新增

- `harmony_agent/`：`config` / `hdc` / `repl` / `board` / `uitree` / `device` / `mcp_server` / CLI
- `tools/deploy.py`（部署板端，自动备份 + `--restore` 还原）、`tools/selftest.py`（真机验收）、`tools/mcp_smoke.py`（MCP 自检）
- `tests/test_core.py`：30 个单测，**不需要手机也不需要板子**
- `docs/AGENT.md`：协议、CLI、MCP 接入、排查表、诚实的边界

### 关键更正（推翻旧结论）

- 第 5 条推论「写进 `boot.py` 就能常驻、避免重枚举」**不成立**：实测每个 `mpremote` 进程都会软复位，
  板内全局变量不跨连接（`FINDINGS.md` #18）。
- 换成**常驻 raw REPL 会话**（`harmony_agent/repl.py`，自实现协议）：命令往返 **2.4s → 0.015s**，
  设备只枚举一次，且第 14 条的 IME 拼音组合区跨命令保留。

### 板端改动

- `board/boot.py`：开机初始化复合设备（等 5s，失败不阻塞启动）
- `board/main.py`：改成空壳，让 REPL 留给主机
- `board/combo.py`：新增 `status()` / `ensure()` / `release()`；`init()` 增加 `wait_ms`
- 部署前自动备份原固件到 `.board-backup/<时间戳>/`（含原调光灯项目的 `config.json`，已 gitignore），
  `python tools/deploy.py --restore` 可一键还原

### 验收结果（12-03 实机）

| 项目 | 结果 |
|---|---|
| `python -m unittest discover -s tests` | **30 passed** |
| `python tools/selftest.py` | **11/11 PASS，16.2s**（HarmonyOS 7.0.0.115 / VOL-AL00 / API 26） |
| `python tools/mcp_smoke.py` | **5/5 replies OK**（initialize / tools/list / status / observe / stop） |
| 观察耗时 | dumpLayout ≈ 2.3s；含截图 ≈ 3.5s |
| 动作耗时 | HID 滑动 0.4s；单条命令往返 0.015s |

### 新能力

- **观察编号**：60s 过期、单次使用、必须是当前观察，动作带错编号直接拒绝
- **元素寻址**：按编号或按文字定位，并自动上溯到可点容器（`FINDINGS` #17）
- **归一化坐标** 0..1000，换分辨率不用改脚本
- **屏幕状态识别**：`lockscreen` / `lockscreen-pin` / `home` / `app`（按系统组件 id 推断，不看像素）
- **无板子降级**：`--input hdc` 全部走 `uitest uiInput`

### 仍未做（下一步优先级）

1. 视觉兜底（VLM）与任务循环：截图 → 判断 → 动作 → 断言，带重试与预算
2. 分辨率参数化：描述符里 1320×2232 仍硬编码
3. 备忘录 7 步改写成真正的自动任务（当前 selftest 只做翻页与内容断言，不碰 App）
4. 锁屏链路：有意留给人（不保存、不自动输入 PIN）

### 12-03 追加：任务循环骨架（provider + runner）

- `harmony_agent/provider.py`：OpenAI 兼容的视觉端点（纯 urllib，无 SDK）；JSON 解析容忍
  代码围栏/前后废话/尾逗号；API key 只从环境变量读，报错中打码。
- `harmony_agent/agent.py`：`Runner` 循环 —— 观察 → 模型出一个动作 → 校验 → 执行 → 再观察，
  把「屏幕有没有变」喂回模型；有步数预算与时间预算；结束（含异常）一定 `stop`。
- CLI：`python -m harmony_agent run "<目标>" --max-steps 15 --budget 300`。
- `tests/test_agent.py`：16 个离线单测（假设备 + 脚本化模型），覆盖未变化屏幕、未知动作拒绝、
  动作失败、步数/时间预算、模型无输出、结果可序列化。全仓单测合计 **46 个**。
- **未验证**：没有接真模型在真机上跑过完整目标。

### 12-03 追加：识别「拔线」与自动降级（`probe`）

- 发现 `is_open()` 在**物理拔线后仍为 true**（陈旧状态），只看它会把动作发往没人接收的端点。
- 新判据：短超时 `send_report` —— **手机在插着时返回 True / 0ms，拔掉后返回 False**（12-03 实测）。
  板端 `combo.probe()`，主机 `harmony_agent probe`，`status` 新增 `hid_live` / `hid_endpoints` / `input_effective`。
- 自动降级：HID 不可用但 HDC 可达时，动作走 `uitest uiInput`（点击/滑动/文本），
  `input_effective` 会如实显示 `hdc`，不会假装 HID 正常。
- `tools/deploy.py` 的验证也修了：手机没插时不再误报 FAILED，而是 `SKIPPED`（板子应答 + 固件已装）。
- 单测 46 → **49**（新增 `parse_probe` 的 3 个用例）。
