# LY无感翻译 · 设计说明

> 面向实现的设计文档：需求边界、技术选型取舍、分层与数据流、错误模型、验收标准、已知风险。
> 对应实现见同目录源码，任务拆解见 `TASK.md`。

---

## 1. 需求理解

原始需求可以拆成 5 组约束：

| 组 | 要求 | 本质诉求 |
| --- | --- | --- |
| 功能 | 上输入下输出、实时翻译、互换方向、一键复制带反馈 | 翻译动作要"顺手"，不打断心流 |
| 交互 | 置顶开关、无边框、小巧、快捷键 | 像便利贴一样贴在桌面上，随叫随到 |
| 性能 | 启动快、体积小 | 不能是"打开要等三秒、装了 200MB"的重型软件 |
| 能力 | 仅中英互译、联网接口、地址与鉴权可配置、异常友好 | 接口是外置资源，不能焊死在代码里 |
| 交付 | 源码 + 依赖 + 运行方式 + 单 exe 打包 | 拿到就能跑、能自己改 |

**明确不做**（避免范围蔓延）：划词翻译、截图 OCR、语音、多语种、历史记录、账号体系、自动更新。

---

## 2. 技术选型：三个方案与取舍

| 方案 | 体积 | 冷启动 | 无边框/圆角/阴影 | 依赖门槛 | 结论 |
| --- | --- | --- | --- | --- | --- |
| **A. Python + PySide6（Qt6）+ PyInstaller** | 单 exe ≈ 35 MB | ≈ 1 s（单文件解包后） | 原生支持，自绘成本低 | 只需 pip | ✅ **采用** |
| B. Python + tkinter + PyInstaller | ≈ 11 MB | ≈ 0.5 s | 需全自绘，圆角/阴影难做，中文 IME 与高 DPI 体验差 | 无需三方包 | ❌ 本机 Python 发行版不带 tkinter/tcl，无法构建与验证；且 UI 质感达不到"精致小工具" |
| C. C# WinForms/WPF 单文件 | ≈ 15–60 MB | ≈ 0.3 s | 好 | 需 .NET SDK | ❌ 本机无 .NET SDK，交付后用户也需装 SDK 才能改 |
| D. Electron / Tauri | 150 MB+ / 5 MB | 慢 / 快 | 好 | Node/Rust 工具链 | ❌ Electron 与"轻量"直接冲突；Tauri 需 Rust 环境，二次开发门槛高 |

**为什么最终选 A**：

1. 需求里"体积小/启动快"是**相对**要求（对比 Electron 类工具），Qt 单文件 35 MB、启动 1 秒级，已在可接受区间；
2. 需求同时强要求"代码结构清晰、便于扩展"——Python + Qt 的分层与可读性明显优于纯 ctypes 自绘；
3. 唯一依赖 `PySide6-Essentials`（LGPL，可商用分发），比 PyQt5（GPL）在分发许可上更干净；
4. 本机可完成"构建 + 真机运行 + 截图验证"，交付质量可被证明。

> 体积优化留了接口：`build.py::EXCLUDES` 已剔除 QtQml/QtQuick/QtSql 等未用模块；若后续想再压，可切换 `--onedir` 或改用 UPX（会略微影响杀软误报率）。

---

## 3. 架构分层

```
┌──────────────────────────────────────────────┐
│ main.py        入口：参数 → 单实例 → QApplication │
├──────────────────────────────────────────────┤
│ ui/  （表现层，只认 Translator 与 TranslateError）│
│   main_window.py  布局 / 交互 / 线程调度 / 托盘   │
│   widgets.py      图标按钮、面板、自绘标题栏      │
│   theme.py        颜色常量 + QSS                │
│   icons.py        SVG 现画图标 + 程序图标        │
├──────────────────────────────────────────────┤
│ translator.py （逻辑层，与界面零耦合）           │
│   Translator  门面：校验 → 重试 → 错误归一       │
│   Provider    协议实现：openai / generic        │
│   http_request 传输：超时/HTTP/SSL/DNS 统一映射  │
├──────────────────────────────────────────────┤
│ config.py （数据层）                            │
│   默认值 ← 程序目录 config.json ← 用户目录       │
│   ← --config ← 环境变量；校验只告警不崩溃        │
└──────────────────────────────────────────────┘
        hotkey.py（OS 能力） / single_instance.py
```

依赖方向严格单向：`ui → translator → config`，`translator` 不 import 任何 `ui` 模块。这样后续做「划词翻译」「命令行批量翻译」时可以只复用 `translator`。

---

## 4. 关键设计

### 4.1 实时翻译：防抖 + 版本号

```
键入 → textChanged → 重启 450ms 定时器 → 到时发请求（req_id += 1）
                                          ↓
                                  QThreadPool 工作线程
                                          ↓
                         done/failed(req_id, ...) 回主线程
                                          ↓
                    req_id != 当前 req_id  → 直接丢弃（过期结果）
```

- **为什么不用 QThread + moveToThread**：一次翻译是一次性短任务，`QRunnable + 线程池` 更轻，不用管线程生命周期；
- **为什么要版本号**：用户快速改字时会有多个在途请求，网络返回顺序不定；不带版本号会出现"旧译文覆盖新译文"的经典 bug；
- **为什么清空输入要 `req_id += 1`**：让在途请求全部失效，避免清空后又被旧结果填回来。

### 4.2 互换方向：方向与内容一起换

`互换` 不是简单翻转标签，而是把「译文」搬进输入框、把「原文」搬进译文框并翻转方向。这样语义闭环：互换后看到的仍然是一对正确的原文/译文，且不会自动再发一次请求（省一次网络与 token）。

### 4.3 无边框窗口

- `FramelessWindowHint` + `WA_TranslucentBackground`，外层留 16px 透明边距给阴影；
- 卡片 `QFrame#Card` 用 QSS 画白底 + 14px 圆角 + `QGraphicsDropShadowEffect`；
- 标题栏自绘，`mousePress/Move` 记录 `globalPosition - frameGeometry.topLeft()` 做拖拽；
- 右下角 `QSizeGrip` 提供缩放；
- **置顶切换**：`setWindowFlag(Qt.WindowStaysOnTopHint, on)` 会让窗口隐藏，因此切换前后保存/恢复 `geometry` 并 `show()`，否则窗口会跳到屏幕左上角。

### 4.4 配置外置

- 优先级：内置默认值 → `<exe目录>/config.json` → `%APPDATA%/LY无感翻译/config.json` → `--config` → 环境变量；
- 首次启动自动在用户目录生成带注释的模板（绿色版也可放 exe 旁）；
- **校验只告警不抛异常**：某个字段类型错就回退默认值并记入 `warnings`，界面状态栏提示，程序照常启动；
- 运行期状态（窗口位置/尺寸/置顶）单独存 `state.json`，不污染用户手写的配置。

### 4.5 接口协议抽象

`BaseProvider.translate(text, source, target) -> str` 是唯一约定，内置两种实现：

| provider | 适用 | 关键配置 |
| --- | --- | --- |
| `openai` | 任意 Chat Completions 兼容服务 | `endpoint` / `api_key` / `model` / `temperature` |
| `generic` | 非 Chat 类 REST 接口 | `request.method` / `body` 模板 / `response_path`（点号路径，支持列表下标） |

`generic` 的 `endpoint` 与 `body` 都支持 `{text}` `{source}` `{target}` 占位符：后者按 JSON 字符串转义，前者按 URL 百分号编码；`GET/HEAD` 自动不带请求体。**新增协议只需继承 BaseProvider + 注册进 PROVIDERS，界面零改动。**

### 4.6 错误模型

所有异常收敛成 `TranslateError(code, message, hint)`：

| code | 触发 | 界面表现 |
| --- | --- | --- |
| `config` | 未配置 endpoint | 红字「还没配置翻译接口」+ tooltip 指引 |
| `timeout` | socket 超时 | 「请求超时（15 秒）」+ 建议调大 timeout |
| `network` | DNS / 连接 / TLS 失败 | 提示检查网络与代理 |
| `auth` | HTTP 401/403 | 提示 key 失效 |
| `rate` | HTTP 429 | 提示稍后再试或查额度 |
| `server` | HTTP 5xx | 可重试 |
| `http` | 其他 4xx | 带接口返回片段 |
| `response` | JSON 解析失败 / 结构不符 / 路径取不到 | 提示检查 endpoint 或 response_path |
| `empty` | 返回空译文 | 提示提示词或模型异常 |
| `too_long` | 超 `max_chars` | 提示分段 |

**重试策略**：仅对 `timeout/network/server` 重试（默认 1 次，0.35s 线性退避）；`auth/rate/response` 不重试——重试也只会更糟。

### 4.7 快捷键

- **窗口内**：`QShortcut`（`Ctrl+Enter` / `Ctrl+Shift+C` / `Ctrl+Shift+S` / `Esc`）；
- **全局**：`ctypes` 直接调 `RegisterHotKey` + 独立线程 `GetMessageW` 消息循环，命中后通过 Qt 信号回主线程（跨线程 emit 走队列连接，安全）；
- 注册失败（被占用）不崩溃，收集到 `failed` 列表并在状态栏提示，功能降级但可用；
- 不引入 `keyboard`/`global-hotkeys` 等三方库，避免额外依赖与 hook 注入风险。

### 4.8 翻译历史（v1.1.0）

需求只说"记录最近 20 个"，但直接实现会踩一个坑：**自动翻译是边打字边触发的**，输入一句话会产生 5–15 次成功回调，逐条记录的话历史里全是"你 / 你好 / 你好世…"的中间态。

所以采用「延迟提交 + 前缀合并」：

```
翻译成功 → 放进 pending（不落库）→ 启动 1.5s 定时器
           └─ 期间又翻译成功？
                 ├─ 新原文与 pending 是前缀关系（在打字/删字）→ 覆盖 pending
                 └─ 不是前缀关系（换了一句）→ 先把 pending 落库，再等新的
另外：清空输入 / 互换方向 / 退出程序 时强制提交
```

- **前缀关系判据**：`a.startswith(b) or b.startswith(a)`。这样"连翻两句"不会互相覆盖，"逐字输入"又只留最终版。
- **去重**：同原文 + 同方向再翻一次 → 合并置顶并更新译文，不产生重复条目。
- **存储**：`%APPDATA%/LY无感翻译/history.json`，定长 20（`ui.history_limit`，5–200 可调）；单条超过 4000 字截断，防止贴长文撑爆文件。
- **容错**：文件缺失 / JSON 损坏 / 字段脏 → 当作空历史，下次写入自动重建，不影响启动。
- **交互**：标题栏列表按钮 → `Qt.Popup` 弹层（点击外部自动关闭）→ 点条目恢复「方向 + 原文 + 译文」，且**不重新发起翻译**（否则又会覆盖刚恢复的内容）。

---

## 5. 验收标准（逐条对应需求）

| # | 需求 | 验收方式 | 状态 |
| --- | --- | --- | --- |
| 1 | 上框输入、下框输出 | 界面存在可编辑输入框与只读输出框 | ✅ |
| 2 | 实时输出英文 | 停输入 450ms 自动请求；`test_translate_flow` | ✅ |
| 3 | 上下互换按钮 | 方向与内容同时互换；`test_swap_switches_direction_and_content` | ✅ |
| 4 | 一键复制 + 成功反馈 | 按钮变绿「✓ 已复制」+ 状态栏提示，1.5s 复原；`test_copy_feedback` | ✅ |
| 5 | 置顶开关 | 图钉按钮 / 托盘菜单；`test_topmost_toggle` | ✅ |
| 6 | 无边框、小巧 | 无系统边框，默认 470×366，可缩放 | ✅ |
| 7 | 快捷键触发翻译/复制 | 窗口内 + 全局两套 | ✅（全局热键逻辑已实现，注册结果依赖本机占用情况） |
| 8 | 启动快、体积小 | 单文件 35.5 MB，冷启动约 1 秒级 | ✅ |
| 9 | 仅中英互译 | 方向仅 zh/en | ✅ |
| 10 | 接口地址与鉴权可配置 | 全部来自 config.json / 环境变量，代码无硬编码密钥 | ✅ |
| 11 | 超时/失败/异常友好提示 | 10 类错误码 + 建议文案；`HttpErrorMappingTest` + 真实 401 验证 | ✅ |
| 12 | 源码 + 依赖 + 运行 + 打包 | README 三节 + build.bat/build.py | ✅ |
| 13 | 分层清晰可扩展 | ui / translator / config 三层，Provider 可插拔 | ✅ |
| 14 | 翻译历史（最近 20 条） | 标题栏按钮弹出面板，点条目恢复方向+原文+译文；`test_history_*` 共 6 项 | ✅ |

---

## 6. 风险与兜底

| 风险 | 影响 | 兜底 |
| --- | --- | --- |
| 用户没填 key | 翻译全失败 | 首启即生成模板 + 状态栏红字指引 + `tools/netcheck.py` 自检 |
| 全局热键被占用 | 快捷键失效 | 降级提示，窗口内快捷键仍可用 |
| 接口返回格式与预期不符 | 显示""或报错 | `response` 错误码 + 返回片段写进 tooltip，便于用户自查 |
| 网络抖动 | 偶发失败 | 仅对可恢复错误重试 1 次 |
| 杀软误报 PyInstaller 产物 | 无法启动 | README 说明 + 可切 `--onedir` 重打包 |
| 单文件解包慢 | 首启略慢 | 提供 `--onedir` 选项 |
| 多显示器/分辨率变化 | 窗口跑到屏幕外 | 启动时校验坐标是否落在任一屏幕内，否则居中 |

---

## 7. 后续可扩展点

1. **划词翻译**：全局热键复制选中文本 → 复用 `Translator`，UI 侧只需一个悬浮气泡窗；
2. **历史记录**：SQLite（stdlib）落盘，`state.json` 同级目录；
3. **暗色主题**：`theme.py` 的 `COLORS` 参数化 + 系统主题监听；
4. **流式输出**：`openai` provider 打开 `stream: true`，用 SSE 逐字回填，感知延迟更低；
5. **本地模型直连**：已可通过 `endpoint: http://127.0.0.1:11434/v1/...` 支持 Ollama，无需改代码。
