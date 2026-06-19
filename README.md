# Claude Code UI

**Third-Party Desktop GUI Wrapper for Claude Code CLI** — 给 Claude Code 命令行工具穿上图形界面。

A native desktop application that provides a modern chat interface for Claude Code, reading your local session history and enabling real-time streaming conversations. Featuring a Catppuccin Mocha dark theme inspired by the Ghostty terminal ecosystem.

> **性质**: 第三方桌面 GUI 客户端（Third-Party Desktop GUI Client），非官方 Anthropic 产品。

![License](https://img.shields.io/badge/license-MIT-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-green)
![Platform](https://img.shields.io/badge/platform-Windows%2011-lightgrey)

---

## 功能 / Features

### 会话管理
- 自动读取所有本地 `.claude/projects/*.jsonl` 会话文件
- 按时间分组（今天 / 昨天 / 本周 / 更早）
- 实时搜索过滤（标题 + 内容关键词）
- 新建 / 重命名 / 删除 / 导出会话
- 右键上下文菜单、撤销关闭（Ctrl+Shift+T）

### 消息渲染
- **Markdown** 完整渲染（表格、列表、引用、链接、图片）
- **代码高亮** — 190+ 语言语法高亮（highlight.js），带语言标签和复制按钮
- **工具调用面板** — 可展开查看完整参数 JSON 和返回结果
- **思考过程** — 可折叠/展开的思考块

### 流式聊天
- SSE 实时流式输出，打字指示器动画
- 自动滚到底部，手动上滚时不强制滚动
- 发送 / 停止控制

### 键盘快捷键
| 快捷键 | 功能 |
|--------|------|
| `Ctrl+N` | 新建会话 |
| `Ctrl+K` | 命令面板 |
| `Ctrl+B` | 切换侧栏 |
| `Ctrl+I` | 切换检查器 |
| `Ctrl+Enter` | 发送消息 |
| `Shift+Enter` | 换行 |
| `Ctrl+W` | 关闭当前会话 |
| `Ctrl+Shift+T` | 恢复最近关闭的会话 |
| `Ctrl+1~9` | 切换到第 N 个会话 |
| `Ctrl+↑/↓` | 上/下一个会话 |
| `Escape` | 清空输入 / 停止生成 |

### 其他
- **命令面板** (`Ctrl+K`) — 搜索并执行所有命令
- **字体缩放** — 80%-150% 滑块，设置自动保存
- **检查器面板** — 会话统计、快捷操作
- **状态持久化** — 记住最后打开的会话、侧栏状态、字体设置
- **100% 离线** — 所有 JS 库本地化，零 CDN 依赖
- **原生桌面窗口** — pywebview + Edge WebView2，无浏览器边框

---

## 技术栈 / Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.10+ / FastAPI / uvicorn |
| Frontend | Vanilla HTML/CSS/JS (零框架) |
| Markdown | marked.js (MIT) |
| Syntax Highlight | highlight.js (BSD-3) |
| Streaming | Server-Sent Events (SSE) |
| Desktop Window | pywebview + Edge WebView2 |
| Theme | Catppuccin Mocha (MIT) |

---

## 安装与使用 / Installation

### 前提 / Prerequisites
- **Windows 11**（WebView2 预装）
- **Python 3.10+** 在 PATH 中
- **Claude Code CLI** 已安装 (`claude` 命令可用)

### 方式一：一键启动（推荐）
```
双击 start.bat
```
会弹出菜单选择：
- `[1]` 浏览器模式（Edge/Chrome --app 无边框窗口）
- `[2]` 原生桌面窗口（pywebview）
- `[3]` 仅启动服务器（手动打开浏览器访问 http://localhost:3456）

### 方式二：命令行
```bash
pip install fastapi uvicorn sse-starlette pywebview
python server.py
# 浏览器打开 http://localhost:3456
```

### 方式三：原生桌面窗口
```bash
python native_launcher.py
```

---

## 项目结构 / Project Structure

```
claude-code-ui/
├── README.md
├── LICENSE              # MIT
├── NOTICE.md            # 第三方库版权声明
├── .gitignore
├── requirements.txt
├── server.py            # FastAPI 后端 + JSONL 解析 + SSE
├── native_launcher.py   # pywebview 原生桌面窗口
├── start.bat            # 一键启动（可选浏览器/原生）
├── start_native.bat     # 原生桌面窗口直接启动
└── static/
    ├── index.html       # 前端 SPA（HTML+CSS+JS 全内联）
    └── vendor/          # 离线第三方库
        ├── marked.min.js
        ├── highlight.min.js
        └── atom-one-dark.min.css
```

---

## 设计参考 / Design Credits

- **配色方案**: [Catppuccin Mocha](https://github.com/catppuccin/catppuccin) — MIT License
- **设计哲学**: 参考了 Ghostty 终端模拟器的分屏布局、键盘快捷键体系和状态持久化理念
- **字体**: Noto Sans SC (UI) / Cascadia Code (等宽)

**所有代码均为自主编写，未复制任何外部源码。** 仅设计理念和配色方案参考了开源项目。

---

## 许可 / License

本项目代码采用 [MIT License](LICENSE)。

捆绑的第三方库：
- **marked.js** — MIT License
- **highlight.js** — BSD-3-Clause License
- **Catppuccin** — MIT License

详见 [NOTICE.md](NOTICE.md)。

---

## 常见问题 / FAQ

**Q: 这会增加 Claude Code 的 token 消耗吗？**
不会。本工具直接读取本地 JSONL 会话文件，所有数据完全在本地处理，不经过任何外部服务器。

**Q: 支持 macOS / Linux 吗？**
目前仅支持 Windows 11。macOS/Linux 可通过浏览器模式运行（`python server.py` 后访问 localhost:3456），原生窗口需要适配。

**Q: 新会话的消息会保存吗？**
通过本工具发送的消息通过 `claude --print` 执行，Claude Code 会自动将会话保存到 `.claude/projects/` 目录。
