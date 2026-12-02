# LY无感翻译

一个 **Windows 桌面级中英互译小工具**：无边框、可置顶、随开随用。上面输入中文，下面即时出英文，一键互换方向、一键复制。

- 界面：PySide6（Qt6）自绘无边框圆角窗口，体积与启动速度都按"小工具"的标准控制
- 翻译：走**可配置的在线接口**，默认适配任意 OpenAI Chat Completions 兼容服务（DeepSeek / 通义 / Kimi / 硅基流动 / 本地 Ollama / 自建网关），也支持自定义 HTTP 模板适配非 Chat 类接口
- 打包：PyInstaller 单文件 exe，免安装、双击即用、无需 Python 环境

![界面预览](assets/screenshot.png)

---

## 1. 功能一览

| 功能 | 说明 |
| --- | --- |
| 上下双栏 | 上栏输入、下栏只读译文，字数实时统计 |
| 实时翻译 | 停止输入 `debounce_ms` 毫秒后自动翻译；过期请求会自动丢弃，不会出现串行错乱 |
| 互换方向 | 一键交换「中文 ⇄ English」并把两侧内容一起换位（旧译文直接变成新原文） |
| 一键复制 | 复制译文后按钮变绿显示「✓ 已复制」，1.5 秒后复原；无译文时给出红色提示 |
| 始终置顶 | 标题栏图钉按钮 / 托盘菜单随时开关，关闭后回到普通窗口层级 |
| 快捷键 | 窗口内与全局热键双套（见下表） |
| 托盘常驻 | 最小化到托盘，热键随时呼出；单击托盘图标切换显示 |
| 单实例 | 重复双击 exe 不会开出第二个窗口，直接唤起已运行的实例 |
| 记忆位置 | 退出前的位置、尺寸、置顶状态自动保存 |
| 翻译历史 | 标题栏列表按钮，默认留最近 20 条（`ui.history_limit` 可改）；点条目一键恢复原文 / 译文 / 语言方向；同句反复修改自动合并，只留最终版 |
| 错误提示 | 超时 / 鉴权 / 限流 / 服务端 / 返回格式异常都有明确中文提示和改进建议 |

### 快捷键

| 作用 | 窗口内 | 全局（任意软件中生效） |
| --- | --- | --- |
| 显示 / 隐藏窗口 | — | `Ctrl+Alt+T` |
| 立即翻译 | `Ctrl+Enter` | `Ctrl+Alt+Enter` |
| 复制译文 | `Ctrl+Shift+C` | `Ctrl+Alt+C` |
| 互换方向 | `Ctrl+Shift+S` | — |
| 收起窗口 | `Esc` | — |

热键全部写在 `config.json` 的 `hotkeys` 段，可自由修改；被其他软件占用时界面会提示，功能自动降级不影响使用。

点标题栏最左边的列表按钮，可以翻最近 20 条翻译记录，点任意一条就把原文、译文和语言方向一起装回窗口：

![翻译历史](assets/history.png)


---

## 2. 目录结构

```
LY无感翻译/
├── main.py                  # 程序入口（参数解析 / 单实例 / 启动窗口）
├── app/
│   ├── config.py            # 配置加载、合并、校验（不硬编码任何接口信息）
│   ├── translator.py        # 翻译逻辑层：HTTP 封装 + Provider + 错误归一 + 重试
│   ├── hotkey.py            # Windows 全局热键（ctypes 调 user32，无第三方依赖）
│   ├── single_instance.py   # 单实例保护（QLocalServer 命名管道）
│   ├── history.py           # 翻译历史：定长、去重合并、落盘
│   └── ui/
│       ├── main_window.py   # 主窗口：布局、交互、线程调度、托盘、历史提交
│       ├── history_popup.py # 历史弹层（点条目回填、清空）
│       ├── widgets.py       # 可复用控件：图标按钮、面板、自绘标题栏
│       ├── theme.py         # 颜色常量 + 全局 QSS（换主题只改这里）
│       └── icons.py         # SVG 现画图标 + 程序图标（无二进制资源依赖）
├── tests/                   # 67 个离线测试（逻辑 + 界面冒烟，不联网）
├── tools/
│   ├── netcheck.py          # 接口自检：不开界面，直接跑一次真实请求
│   └── preview.py           # 离屏渲染几种界面状态，用于核对布局
├── config.example.json      # 配置样例
├── requirements.txt         # 运行依赖（只有 PySide6-Essentials）
├── requirements-build.txt   # 打包依赖（多一个 PyInstaller）
├── build.py                 # 打包脚本（自动生成 ico → 调 PyInstaller）
├── build.bat                # 双击打包（自动建 venv 装依赖）
└── run.bat                  # 双击本地运行
```

分层原则：**配置 / 翻译 / 界面三层互不越界**。界面层只认 `Translator.translate()` 和 `TranslateError(code/message/hint)`；换接口协议只动 `translator.py` 的 Provider，换皮肤只动 `theme.py`。

---

## 3. 本地运行

### 3.1 环境

- Windows 10 / 11（x64）
- Python 3.10+（开发用 3.13 验证通过）

### 3.2 三步跑起来

```bash
# 1) 建虚拟环境并装依赖
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2) 启动
.venv\Scripts\python.exe main.py
```

或者直接**双击 `run.bat`**（会自动完成上面的步骤）。

### 3.3 填配置（必须）

首次启动会在 `%APPDATA%\LY无感翻译\config.json` 自动生成一份模板，把 `api.api_key` 填上即可：

```json
{
  "api": {
    "provider": "openai",
    "endpoint": "https://api.deepseek.com/chat/completions",
    "api_key": "sk-你的key",
    "model": "deepseek-chat",
    "timeout": 15,
    "retries": 1
  }
}
```

> 也可以把 `config.json` 直接放在 exe 同目录（绿色版），它比用户目录优先级更高。
> 临时换 key 不用改文件：`set LY_API_KEY=sk-xxx` 后启动即可（支持 `LY_ENDPOINT` / `LY_MODEL` / `LY_TIMEOUT` / `LY_PROVIDER`）。

配置改完**重启程序**生效。验证是否可用：

```bash
.venv\Scripts\python.exe tools/netcheck.py
```

### 3.4 其他常见接口怎么配

**通义 / Kimi / 硅基流动 / OpenAI**（都是 Chat Completions 兼容）：

```json
{ "api": { "endpoint": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
           "api_key": "sk-xxx", "model": "qwen-plus" } }
```

**本地 Ollama**（无需联网、无需 key）：

```json
{ "api": { "endpoint": "http://127.0.0.1:11434/v1/chat/completions",
           "api_key": "", "model": "qwen2.5:7b", "timeout": 60 } }
```

**非 Chat 类接口**（用 `provider: "generic"` + 模板）：

```json
{
  "api": {
    "provider": "generic",
    "endpoint": "https://api.mymemory.translated.net/get?q={text}&langpair=zh-CN|en",
    "api_key": "",
    "request": {
      "method": "GET",
      "body": "",
      "response_path": "responseData.translatedText"
    }
  }
}
```

占位符：`{text}`（自动 URL 编码 / JSON 转义）、`{source}`、`{target}`、`{source_name}`、`{target_name}`。
`response_path` 用点号路径取值，支持列表下标，例如 `data.translations.0.text`。

---

## 4. 打包成单个 exe

```bash
# 方式一：双击 build.bat（自动建 venv、装依赖、打包，产物在 dist\）
# 方式二：手动
.venv\Scripts\python.exe -m pip install -r requirements-build.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python.exe build.py
```

产物：`dist\LY无感翻译.exe`（单文件，免安装）。本机实测：**35.5 MB**，双击到窗口出现约 1 秒级。

可选参数：

| 参数 | 作用 |
| --- | --- |
| `--onedir` | 输出目录版，启动更快（体积总量更大），适合自用 |
| `--console` | 保留控制台窗口，便于看报错（排查闪退时用） |
| `--icon-only` | 只重新生成 `assets/app.ico` |

打包要点：
- ico 是构建时用代码画出来的（`app/ui/icons.py` → `build.py`），仓库里不放二进制资源；
- 已排除 `QtQml/QtQuick/QtSql/QtWebEngine` 等未使用模块以压缩体积；
- 无边框窗口在 exe 下与源码运行表现一致，无需额外的 manifest。

> 首次双击 exe 时 Windows 可能弹出 SmartScreen 提示（未签名程序的正常行为），选择"更多信息 → 仍要运行"即可。

---

## 5. 测试

```bash
# 全部测试（不联网，含离屏界面冒烟）
.venv\Scripts\python.exe -m unittest discover -s tests -v

# 只跑翻译逻辑
.venv\Scripts\python.exe -m unittest tests.test_translator -v
```

覆盖点：文本清洗、模板渲染与响应取值、HTTP 错误码映射、重试策略、配置合并/容错/环境变量覆盖、输入→翻译→复制→互换的完整链路、过期结果丢弃、置顶开关、离屏渲染；历史部分覆盖定长裁切、同源去重、方向区分、坏文件容错、边打字边翻译的合并、连翻两句不互相覆盖、点条目回填、清空。

---

## 6. 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| 状态栏显示「鉴权失败（HTTP 401/403）」 | `api.api_key` 不对或已过期；确认 endpoint 与 key 属于同一家服务 |
| 「请求超时」 | 网络慢或接口无响应：调大 `api.timeout`（如 30），Ollama 这类本地大模型建议 60 |
| 「网络连接失败 / 域名解析失败」 | 检查网络、系统代理、防火墙；公司网络可能需要放行该域名 |
| 「返回结构不符合预期」 | endpoint 指错了（填成了网页地址），或 model 名不存在 |
| 全局热键没反应 | 被其他软件占用，界面右上角会提示；改 `config.json` 里的 `hotkeys` |
| 双击没窗口 | 程序已在托盘（看右下角图标），或热键 `Ctrl+Alt+T` 呼出 |
| 杀毒软件报毒 | PyInstaller 打包程序的常见误报，添加信任即可；也可用 `--onedir` 重新打包 |
| 想改窗口大小/透明度 | `ui.width` / `ui.height` / `ui.opacity`，改完重启 |

---

## 7. 想继续扩展

- **加一个接口协议**：在 `app/translator.py` 里继承 `BaseProvider` 实现 `translate()`，注册进 `PROVIDERS`，再在配置里写对应的 `provider` 名即可 —— 界面层零改动。
- **换皮肤**：`app/ui/theme.py` 的 `COLORS` + `QSS` 一处改完。
- **加语言**：`LANG_NAMES` 补上语言名，`main_window._lang_name()` 补上显示名，方向切换逻辑已按"源/目标"抽象好。
- **划词翻译 / 悬浮窗**：`Translator` 与界面完全解耦，可以直接复用。

---

## 8. 隐私说明

翻译内容会以明文发送到你自己配置的接口服务商，程序本身不收集、不上报任何数据，也不写日志到磁盘。本地只留三个文件，都在 `%APPDATA%\LY无感翻译\`：

- `config.json`：接口与界面配置（含你的 key）
- `state.json`：窗口位置、尺寸、置顶状态
- `history.json`：最近 20 条翻译记录（明文），介意的话删掉这个文件即可，程序会自动重建

请勿用它翻译密钥、密码等敏感信息。

---

## 9. 许可证

本项目采用 [MIT License](LICENSE) 开源，可自由使用、修改、分发，包括商业用途，保留版权声明即可。
