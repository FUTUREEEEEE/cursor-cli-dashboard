# Cursor CLI Dashboard

**Cursor CLI Dashboard**（Cursor CLI 代理监控面板）是一个本地 Web 面板，用于监控 Cursor CLI 交互式 Agent 的运行状态、当前任务与最近回复。

<p align="center">
  <img src="docs/dashboard.png" alt="Cursor CLI Dashboard screenshot" width="900" />
</p>


---

## Features | 功能

| Feature                 | 功能说明                                                                             |
| ----------------------- | ------------------------------------------------------------------------------------ |
| **Agent status**        | 三种状态：`Working` / `Reconnecting` / `Stopped`，与 CLI 会话生命周期对齐            |
| **状态时长**            | 卡片右上角显示当前状态已持续多久（如 `Working · 5m 12s`）                            |
| **Session name**        | 卡片标题使用与 `agent ls` 一致的 `session_name`（来自 `~/.cursor/chats/*/store.db`） |
| **Current instruction** | 展示最新 user 指令；运行中显示 instruction 已执行时长                                |
| **Agent reply**         | 默认展开最近一次 Agent 文本回复                                                      |
| **Smart sorting**       | 按最近交互时间（transcript / hook 活动）降序排列                                     |
| **Live updates**        | Cursor Hooks + statusLine + 每 10s 扫描 transcript，SSE 推送刷新                     |
| **Workspace filter**    | 按 workspace 筛选（默认 `Data` + `home`），支持查看全部历史                          |
| **LAN access**          | 服务监听 `0.0.0.0`，内网浏览器可访问                                                 |
| **tmux service**        | 一键脚本在 tmux 会话中托管后台服务                                                   |

### Status rules | 状态判定（简要）

- **Working**：近期 transcript 更新、正在执行工具（含长时 Shell）、或 Hooks 上报活跃
- **Reconnecting**：仅在有明确 `reconnecting` hook 事件时出现
- **Stopped**：任务结束、Ctrl+C 中断后残留的未完成 tool、或长时间无活动

---

## Quick start | 快速开始

### Requirements | 环境要求

- Python 3.10+
- Cursor CLI，已产生 transcript：`~/.cursor/projects/*/agent-transcripts/<id>/<id>.jsonl`

### Install | 安装

```bash
git clone https://github.com/FUTUREEEEEE/cursor-cli-dashboard.git
cd cursor-cli-dashboard

pip install -e .
chmod +x scripts/*.sh src/collector/*.py
./scripts/install-hooks.sh
```

`install-hooks.sh` 会备份 `~/.cursor/hooks.json`，并保留你已有的 cursor-notify `stop` hook。

在 `~/.cursor/cli-config.json` 中配置 **statusLine** 指向本项目的 collector（`install-hooks.sh` 会提示路径）。

### Run | 运行

```bash
./scripts/run-server.sh
# Local  | 本机:  http://127.0.0.1:8765
# LAN    | 内网:  http://<your-ip>:8765
```

环境变量：

| Variable                | Default                  | Description                      |
| ----------------------- | ------------------------ | -------------------------------- |
| `DASHBOARD_PORT`        | `8765`                   | HTTP 端口                        |
| `DASHBOARD_WORKSPACES`  | `Data,home-XiaqiangTang` | 默认显示的 workspace（逗号分隔） |
| `DASHBOARD_RECENT_DAYS` | `14`                     | 只显示最近 N 天有活动的 agent    |

### tmux (recommended) | tmux 托管（推荐）

```bash
./scripts/tmux-server.sh start    # 启动
./scripts/tmux-server.sh status   # 状态
./scripts/tmux-server.sh attach   # 查看日志
./scripts/tmux-server.sh restart  # 重启
./scripts/tmux-server.sh stop     # 停止
```

---

## Architecture | 架构

```
Cursor CLI
    ├── hooks.json  ──► hook_ingest.py  ──► ~/.cursor-agent-dashboard/state.json
    ├── statusLine  ──► statusline_ingest.py ──► state.json
    └── transcripts ──► scan (every 10s) ──► state.json
                              │
                              ▼
                    FastAPI + SSE (/api/events)
                              │
                              ▼
                         web/ (static UI)
```

---

## API

| Endpoint                         | Description               |
| -------------------------------- | ------------------------- |
| `GET /`                          | Web UI                    |
| `GET /api/agents?workspace=Data` | Agent 列表与统计          |
| `GET /api/agents/{id}`           | 单个 agent 详情           |
| `GET /api/events`                | SSE：state 文件变更时推送 |

---

## Data paths | 数据路径

| Path                                                               | Content                      |
| ------------------------------------------------------------------ | ---------------------------- |
| `~/.cursor-agent-dashboard/state.json`                             | 聚合状态（自动修复损坏尾部） |
| `~/.cursor/projects/<workspace>/agent-transcripts/<id>/<id>.jsonl` | Cursor transcript            |
| `~/.cursor/chats/<hash>/<id>/store.db`                             | `session_name` / mode        |

---

## Development | 开发

```bash
PYTHONPATH=src python3 -m pytest tests/ -q
```

静态状态用例见 `tests/fixtures/status_cases.json`（不依赖线上 agent 状态）。

---

## Publish to GitHub | 发布到 GitHub

1. 将前端截图保存为 **`docs/dashboard.png`**
2. 登录 GitHub CLI：`gh auth login -h github.com -p ssh -w`
3. 执行：`./scripts/publish-github.sh`

将创建公开仓库：<https://github.com/FUTUREEEEEE/cursor-cli-dashboard>

---

## License

MIT
