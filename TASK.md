# LY无感翻译 · 任务拆解与验收

> 每项都带"怎么算做完"，✅ 表示已实现并验证（验证手段见括号）。

## P0 骨架

- [x] 建立项目目录与包结构（`app/`、`app/ui/`、`tests/`、`tools/`）✅
- [x] 依赖锁定：`requirements.txt` / `requirements-build.txt`（venv 实测安装成功）✅
- [x] 配置层 `app/config.py`：多来源合并、类型容错、环境变量覆盖、告警不崩溃 ✅（`tests/test_config.py` 10 项）

## P1 翻译能力

- [x] HTTP 封装：超时 / DNS / TLS / HTTP 状态码统一映射为 `TranslateError` ✅（真实 401、真实错误域名验证）
- [x] `OpenAICompatibleProvider`：Chat Completions 请求体、Bearer 鉴权、响应解析 ✅（打桩 + 真实接口 401 路径）
- [x] `GenericHttpProvider`：URL/Body 占位符、GET 无 body、`response_path` 点号取值 ✅（真实 MyMemory 接口跑通成功路径）
- [x] 文本清洗：去包裹引号 / "译文："前缀 / 首尾空白 ✅（`CleanTranslationTest`）
- [x] 重试策略：仅对 timeout/network/server 重试，指数轻微退避 ✅（`test_retry_then_success` / `test_no_retry_on_auth_error`）
- [x] 长度上限与同语言直通保护 ✅（`test_too_long` / `test_same_language_passthrough`）

## P2 界面

- [x] 无边框圆角卡片 + 阴影 + 可拖拽标题栏 + 右下角缩放 ✅（真机截图核对）
- [x] 上输入 / 下输出双面板，聚焦高亮，字数统计 ✅（`test_initial_state`、截图）
- [x] 语言方向标签 + 互换按钮（方向与内容同时互换）✅（`test_swap_switches_direction_and_content`）
- [x] 复制按钮：`✓ 已复制` 绿色反馈，1.5s 复原；无内容时红色提示 ✅（`test_copy_feedback` / `test_copy_without_result`）
- [x] 置顶开关（标题栏图钉 + 托盘菜单联动）✅（`test_topmost_toggle`）
- [x] 状态栏：就绪 / 输入中 / 翻译中 / 完成+耗时 / 错误（超长自动省略 + tooltip 全量）✅
- [x] 托盘图标与菜单（显示、置顶、打开配置文件、退出）✅（代码路径 + 真机启动）
- [x] 窗口位置/尺寸/置顶状态持久化，越界自动居中 ✅

## P3 交互增强

- [x] 防抖自动翻译 + 手动 `Ctrl+Enter` 模式（配置 `auto_translate` 切换）✅
- [x] 请求版本号，丢弃过期结果 ✅（`test_stale_result_is_ignored`）
- [x] 窗口内快捷键：`Ctrl+Enter` / `Ctrl+Shift+C` / `Ctrl+Shift+S` / `Esc` ✅
- [x] 全局热键：`Ctrl+Alt+T` / `Ctrl+Alt+Enter` / `Ctrl+Alt+C`（ctypes + 独立消息循环，失败降级）✅
- [x] 单实例：重复启动唤起已有窗口 ✅（QLocalServer 命名管道）

## P4 交付

- [x] `build.py`：构建时生成多尺寸 ico → PyInstaller 单文件（含体积打印）✅
- [x] `build.bat` / `run.bat`：双击建环境、运行、打包 ✅
- [x] 单文件 exe 构建成功：`dist/LY无感翻译.exe` 35.5 MB，`--version` 退出码 0 ✅
- [x] `tools/netcheck.py`：无界面接口自检 ✅（真实接口验证通过）
- [x] `tools/preview.py`：离屏渲染 5 种界面状态用于核对布局 ✅
- [x] README（功能、结构、运行、配置、打包、FAQ、隐私）✅
- [x] DESIGN.md（选型对比、分层、关键设计、风险）✅
- [x] 测试：67 项离线用例全绿 ✅

## 缺陷修复记录

### v1.1.0（2026-11-01）新增翻译历史

- [x] `app/history.py`：`HistoryStore` 定长列表 + 同源去重合并 + JSON 落盘 + 坏文件容错 ✅（`tests/test_history.py` 15 项）
- [x] 提交时机：翻译成功后延迟 1.5s 落库，期间若为"继续编辑同一句"（前缀关系）则覆盖，否则先落旧的 ✅（`test_history_merges_intermediate_typing` / `test_history_keeps_two_separate_sentences`）
- [x] 强制提交点：清空输入、互换方向、退出程序 ✅
- [x] `app/ui/history_popup.py`：`Qt.Popup` 弹层，最多显示 5 行后滚动，点击外部自动关闭 ✅（`test_history_button_opens_popup`）
- [x] 标题栏新增历史按钮（列表图标，15px 下清晰），与置顶/最小化/关闭并排 ✅（截图核对）
- [x] 点条目恢复「方向 + 原文 + 译文」，且不重新触发翻译 ✅（`test_apply_history_item_restores_direction_and_text`）
- [x] 弹层底部「清空历史」✅（`test_clear_history`）
- [x] 条数可配：`ui.history_limit`（默认 20，范围 5–200）✅
- [x] 中文省略改为按字体度量计算，中英混排都不溢出 ✅（截图核对）

### v1.0.1（2026-11-01）

- [x] **BUG：点标题栏右上角 × 无反应，关不掉程序**
  - 根因：`TitleBar.__init__` 里 `close_btn.clicked` 漏接到 `close_clicked` 信号（`min_btn`/`pin_btn` 都接了，唯独关闭按钮漏了），信号从未发射，`MainWindow.close()` 自然不会执行。
  - 修复：补上连接，并把三处统一改成 `lambda *_: signal.emit()` 显式写法，避免信号参数（`clicked(bool)`）与无参信号之间的隐式截断差异。
  - 回归测试：`test_close_button_closes_window`、`test_close_button_exits_event_loop`（真实事件循环，确认进程退出而不只是隐藏窗口）、`test_minimize_button_hides_window`、`test_pin_button_emits_toggle`。
  - 真机验证：启动打包后的 exe → 真实鼠标点击 × → 0.5 s 后进程退出（退出码 0）。
- [x] 加固：`closeEvent` 中先 `QThreadPool.clear()` + `waitForDone(800ms)`，避免正在翻译时退出引发工作线程回调已销毁控件。
- [x] 加固：`pin_btn` 的 tooltip 原写「Ctrl+Alt+P」（该热键并未实现），改为「始终置顶（点击切换）」，不留虚假承诺。
- [x] 整理：新增 `APP_TITLE`（带空格显示名）与 `APP_NAME`（目录/进程名）分离，任务栏标题显示为「LY 无感翻译」。

## 遗留 / 待用户确认

- [ ] **真实 API Key 未提供**：成功路径用桩测试 + 公开接口（MyMemory）验证；用 DeepSeek 等真实 key 的成功响应未在本机验证（401 路径已真实验证）。用户填好 key 后跑 `tools/netcheck.py` 即可确认。
- [ ] 全局热键的实际注册结果依赖本机其他软件占用情况（如与截图工具冲突），程序会提示但不阻断使用。
- [ ] 未做代码签名，首次运行会有 SmartScreen 提示（属正常现象，README 已说明）。
