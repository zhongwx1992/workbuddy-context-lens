# WorkBuddy Context Lens

把 WorkBuddy 本机 `~/.workbuddy` 的会话日志变成一份单文件离线洞察看板：**上下文组成、逐步骤 Token 与缓存命中、积分消耗、使用时间、工具/文件/命令活动**。

- 纯 Python 标准库，零依赖（Python ≥ 3.8）
- 只读日志，不联网、不上传、不改任何配置
- 输出单文件 HTML（数据内嵌），离线双击即开
- 支持静态报告与本地实时模式（每次刷新重新解析）

> 灵感来自 [dsh-context](https://github.com/bowenliang123/dsh-context)（DeepSeek Harness 插件），这里针对 WorkBuddy 的日志格式重写，不是移植；功能覆盖约七成，缺失项见下方“能力边界”。

## 安装

### 方式一：放进技能目录（推荐）

```bash
git clone <仓库地址> ~/.workbuddy/skills/wb-context-lens
# 或解压 zip：
unzip wb-context-lens.zip -d ~/.workbuddy/skills/
```

目录结构必须为 `~/.workbuddy/skills/wb-context-lens/SKILL.md`。
之后在 WorkBuddy 对话框直接说：“生成一份上下文洞察报告”“看下我的 token 用量”“统计使用时间”，技能会按描述自动加载。
（团队共享可放到项目的 `.workbuddy/skills/wb-context-lens/`。）

### 方式二：不装技能，直接跑脚本

```bash
python3 scripts/gen_report.py -o wb-context-report.html   # 静态报告
python3 scripts/gen_report.py --serve --port 8787         # 实时模式: http://127.0.0.1:8787/
```

## 用法

```bash
# 静态报告（默认读取 ~/.workbuddy）
python3 scripts/gen_report.py -o wb-context-report.html

# 其他数据目录
python3 scripts/gen_report.py --root /path/to/.workbuddy -o report.html

# 本地实时模式：每次打开/刷新都重新扫描日志并返回最新页面
python3 scripts/gen_report.py --serve --port 8787
```

实时模式只监听 `127.0.0.1`，Ctrl+C 停止；刷新即重新统计，约 0.1 秒/次。

## 报告里有什么

| 区域 | 内容 |
|---|---|
| 总览 KPI | 会话数、计费 Token、缓存命中率、积分、模型步数、工具调用（与失败数） |
| 每日用量 | 输入（缓存命中/未命中）+ 输出的堆叠柱，悬停看数值 |
| 活跃热力图 | 近 8 周每日 Token 强度 |
| 使用时间 | 活跃天数、使用跨度、实际耗时（模型 + 工具）、日均、每日实际耗时柱 |
| 上下文组成 | 各会话最新 `context-usage` 快照汇总（系统提示词/对话/工具定义/MCP/技能注入） |
| 模型 / 工具分布 | 按 Token 的模型占比、Top 工具调用次数 |
| 会话卡片 | 使用时间（首次 → 最后活跃 + 跨度）、Token、积分、步数、命中率、上下文占用条；支持搜索与排序 |
| 会话详情 | 当前上下文组成条（相对模型窗口）、Token 四段拆分、上下文时间线（Total/Delta，疑似压缩 ▼、模型切换 ◆，点柱看步骤明细）、组成演化、工具/技能/文件/命令活动、逐步明细表 |

## 数据口径

- **Token / 缓存 / 积分**：每条模型调用的 `providerData.rawUsage`（`prompt_tokens`、`completion_tokens`、`reasoning_tokens`、`prompt_cache_hit_tokens`、`credit`）。
- **上下文分类**：`context-usage` 记录的 `usageByCategory`（`systemPrompt` / `conversation` / `tools` / `mcp` / `skills`）；窗口大小取 `workbuddy.db` 的 `sessions.context_window` 或 `session_usage.size`。
- **使用时间**：按步骤发生时间；实际耗时 = 模型调用耗时（`model_calls.duration_ms`）+ 工具执行耗时（同 `callId` 的 `function_call` 与 `function_call_result` 时间差）。
- **缓存命中率** = 缓存命中输入 / 计费输入。

## 能力边界

- ❌ 内容级 Context Browser：日志不落盘每次请求的完整提示词，无法看提示词原文/系统提示词 diff
- ❌ 多 Agent 协作 / Fleet 视图
- ⚠️ “疑似压缩”由上下文骤降推断，不是官方事件
- ⚠️ 旧会话缺少 `rawUsage` 的步骤不计用量；部分早期日志记录稀疏
- ⚠️ 只显示官方 `credit`，不按模型单价换算人民币
- ⚠️ 仅在 macOS 验证，Windows 未测试

## 隐私

- 只读 `~/.workbuddy` 下的 `projects/**/*.jsonl` 与 `workbuddy.db`；不联网、不上传。
- **生成的 HTML 内嵌你的会话片段**（文件路径、命令、回答摘要）。不要上传公开或转发给第三方；要分享请分享本仓库/技能包，让对方在自己机器上生成自己的报告。
- 实时模式默认只监听 `127.0.0.1`，不要改成 `0.0.0.0`。

## 许可证

[Apache-2.0](LICENSE)
