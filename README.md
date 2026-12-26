# WorkBuddy Context Lens

把 WorkBuddy 本机 `~/.workbuddy` 的会话日志变成一份**单文件离线 HTML 洞察看板**：上下文组成、逐步骤 Token 与缓存命中、积分消耗、使用时间、工具 / 文件 / 命令活动。

- **纯 Python 标准库，零第三方依赖**（Python ≥ 3.8，仅用 `argparse` / `glob` / `json` / `sqlite3` / `http.server` 等）
- **只读日志与数据库**：不联网、不上传、不修改任何配置或数据
- 输出单文件 HTML（统计数据直接内嵌），离线双击即开
- 支持**静态报告**（生成一次）与**本地实时模式**（每次刷新重新解析磁盘日志）

> 灵感来自 [dsh-context](https://github.com/bowenliang123/dsh-context)（DeepSeek Harness 插件），本项目针对 WorkBuddy 的日志格式独立实现，并非移植；功能覆盖与局限见文末“能力边界”。

## 目录结构

```
workbuddy-context-lens/
├── SKILL.md                    # WorkBuddy 技能清单（name: wb-context-lens）
├── scripts/
│   ├── gen_report.py           # 解析 JSONL + workbuddy.db，生成 HTML / 启动实时服务
│   └── report_template.html    # 看板页面模板（含 __DATA__ / __LIVE__ 占位符）
├── LICENSE                     # Apache-2.0
└── .gitignore                  # 排除本地生成的报告文件
```

## 安装

### 方式一：作为 WorkBuddy 技能安装（推荐）

```bash
git clone https://github.com/zhongwx1992/workbuddy-context-lens.git \
  ~/.workbuddy/skills/wb-context-lens
```

目录结构必须为 `~/.workbuddy/skills/wb-context-lens/SKILL.md`（技能名以 `SKILL.md` 中的 `name` 为准，是 `wb-context-lens`，与仓库名不同）。团队共享可放到项目的 `.workbuddy/skills/wb-context-lens/`。

之后在 WorkBuddy 对话框直接说“生成一份上下文洞察报告”“看下我的 token 用量”“统计使用时间”等，技能会按描述自动加载并执行 `scripts/gen_report.py`。

### 方式二：不安装技能，直接跑脚本

脚本只依赖标准库，克隆后即可运行：

```bash
python3 scripts/gen_report.py -o wb-context-report.html   # 静态报告
python3 scripts/gen_report.py --serve --port 8787        # 实时模式
```

## 命令行参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--root ROOT` | `~/.workbuddy` | WorkBuddy 数据目录，其下需有 `projects/` 与（可选）`workbuddy.db` |
| `-o, --out OUT` | `wb-context-report.html` | 静态模式输出的 HTML 路径 |
| `--template TEMPLATE` | 脚本同目录的 `report_template.html` | 自定义页面模板（一般无需修改） |
| `--serve` | 关闭 | 启动本地实时 HTTP 服务，每个请求重新扫描日志 |
| `--host HOST` | `127.0.0.1` | 实时服务监听地址。**请勿改成 `0.0.0.0` 或其他非回环地址** |
| `--port PORT` | `8787` | 实时服务端口，占用时可换 `8788` 等 |

```bash
# 默认读取 ~/.workbuddy，输出默认文件名
python3 scripts/gen_report.py

# 指定其他数据目录与输出路径
python3 scripts/gen_report.py --root /path/to/.workbuddy -o report.html

# 实时模式：打开 http://127.0.0.1:8787/ ，Ctrl+C 停止
python3 scripts/gen_report.py --serve --port 8787
```

静态生成后终端会打印一行校验摘要，例如：

```
已生成 wb-context-report.html (789.4 KB) | 日志 57 个, 会话 57 个, 其中 57 个有用量明细, 0 个仅结构无用量, 解析失败 0
```

- **有用量明细**：日志中至少包含一条带 `rawUsage` 的模型调用（工具调用或助手回答）。
- **仅结构无用量**：能解析出会话结构，但没有用量字段（旧格式日志），只保留会话卡片、不参与计量。
- **解析失败**：文件无法打开或读取（当前实现按文件整体跳过，单行 JSON 损坏会被静默忽略）。

实时模式只提供 `/`、`/index.html`、`/wb-context-report.html` 三个路径，其余返回 404；响应带 `no-store` 头，每次刷新都会重新解析并打印耗时（本机 57 个日志文件端到端约 0.1–0.2 秒，含解释器启动）。

## 报告里有什么

页面顶部有时间范围切换：**今天 / 近 7 天 / 近 30 天（默认）/ 全部**。除“活跃热力图”固定展示近 8 周外，总览 KPI、每日用量、使用时间、上下文组成汇总、模型 / 工具分布和会话卡片都会随范围过滤（“全部”下日桶最多回溯 120 天）。

### 总览

| 区域 | 实际内容 |
|---|---|
| KPI 卡片 | 会话数（附活跃天数）、计费 Token（输入 / 输出拆分）、缓存命中率（命中 / 输入）、积分消耗、模型步数（用户轮次 + 工具调用数）、工具调用数（含失败数） |
| 每日用量 | 堆叠柱：缓存命中输入 / 未命中输入 / 输出；“今天”按 24 小时分桶，其余按天；悬停显示当日积分，底部图例给区间合计积分 |
| 活跃热力图 | 近 8 周 × 7 天，按每日计费 Token 着色，悬停看数值（不受顶部时间范围影响） |
| 使用时间 | 活跃天数、使用跨度、实际耗时（模型调用 + 工具执行）、模型调用耗时、工具执行耗时、日均实际耗时，以及每日实际耗时柱 |
| 上下文组成 | 范围内各会话**最新一次** `context-usage` 快照按 5 类汇总（系统提示词 / 对话与工具结果 / 工具定义 / MCP / 技能注入） |
| 模型分布 | 按计费 Token（输入 + 输出）聚合，最多 6 个模型 |
| 工具调用 Top | 按调用次数聚合，最多 8 个工具 |
| 会话卡片 | 搜索标题 / 目录 / 模型 / 会话 ID；排序支持最近活跃、Token、积分、上下文占用；卡片含组成环形图、Token、积分、步数、工具数与失败数、命中率、轮次、上下文占用条（已用 / 窗口）和首次→最后活跃时间 |

### 会话详情

点击任意会话卡片进入：

- **详情 KPI**：用户轮次、模型步数、工具调用（含失败）、计费 Token、缓存命中率、积分。
- **当前上下文组成**：最新 `context-usage` 快照的五类占比条，基准为模型窗口（`context_window` / `session_usage.size`），剩余空间单独标出。
- **Token 统计（全生命周期累计）**：四段拆分——缓存命中输入、未命中输入、推理输出、回答输出，另给单步平均输入；并注明“每次模型请求都重复计入完整上下文，因此累计值远大于窗口大小”。
- **上下文时间线**：每个模型请求一根柱，支持 **Total（累计上下文）/ Delta（每步变化）** 切换；工具步骤蓝色、回答步骤绿色、失败红色；`Δ < -2000` 标红色 ▼（疑似压缩 / 裁剪），相邻步骤模型不同标黄色 ◆；点击柱或下方明细表行可联动查看步骤明细（时间、轮次、上下文与 Δ、输出与推理 Token、缓存命中、耗时与首字延迟 TTFT、积分、模型、内容摘要）。
- **上下文组成演化**：该会话全部 `context-usage` 快照按时间排列的堆叠面积 / 柱图。
- **工具调用**：各工具次数与失败数；“技能加载”只统计显式 `Skill` 工具调用（技能注入的 Token 量见上下文组成的 skills 类）。
- **文件活动**：按读 / 写 / 改分类的文件列表（最多 60 个，悬停看完整路径）；“命令执行（Bash）”按程序名聚合（最多 18 个）。
- **步骤明细表**：序号、时间、轮次、类型、工具 / 摘要、输入、Δ、输出、命中率、耗时、积分、状态；点击行定位时间线。

## 数据来源与口径

### 读取的文件（均为只读）

- `~/.workbuddy/projects/**/*.jsonl`：递归匹配，**一个 JSONL 文件对应一个会话**（文件名即会话 ID），逐行解析 JSON。
- `~/.workbuddy/workbuddy.db`：以 `file:...?mode=ro` 只读 URI 打开，失败时回退 `immutable=1`；仍失败则打印告警并降级为仅解析 JSONL（标题、目录、模型窗口等数据库字段可能缺失，不影响日志统计）。用到两张表：
  - `sessions`：`id`、`title`、`custom_title`、`cwd`、`created_at`、`updated_at`、`model`、`context_window`
  - `session_usage`：`session_id`、`used`、`size`、`updated_at`、`credit_json`（按 `conversationRequestId` 关联到用户轮次）

### 解析的事件类型

| `type` | 用途 |
|---|---|
| `ai-title` | 会话标题（`aiTitle`，缺失时回退数据库 `custom_title` / `title`） |
| `message`（role=user） | 统计用户轮次（`startsNewUserRequest` 或新的 `conversationRequestId`），抽取文本 |
| `message`（role=assistant） | 提取模型回答步骤及其 `rawUsage` |
| `function_call` | 工具调用步骤、参数摘要、文件路径、Bash 程序名及其 `rawUsage` |
| `function_call_result` | 按 `callId` 配对，判定成功 / 失败（`is_error`、`status` 或输出以 error 开头），计算工具执行耗时 |
| `context-usage` | 上下文快照：`contextTokens` 与 `usageByCategory` 五类 |

### 关键口径

- **Token / 缓存 / 积分**：取自每次模型调用的 `providerData.rawUsage`：`prompt_tokens`、`completion_tokens`、`completion_tokens_details.reasoning_tokens`（回退 `completion_thinking_tokens`）、`credit`、`original_credit`；耗时取 `model_calls[0].duration_ms` 与 `time_to_first_token_ms`。
- **缓存命中**：取 `prompt_cache_hit_tokens`、`prompt_tokens_details.cached_tokens`、`cache_read_input_tokens` 三者的最大值；**缓存命中率 = 命中输入 / 计费输入（prompt）**。
- **上下文分类**：`context-usage.usageByCategory` 的 `systemPrompt` / `conversation` / `tools` / `mcp` / `skills`；上下文窗口依次取 `sessions.context_window`、`session_usage.size`，都没有时为 0（详情条不显示百分比）。
- **使用时间**：按步骤时间戳统计；实际耗时 = 模型调用耗时（`duration_ms`）+ 工具执行耗时（同 `callId` 的 `function_call_result` 与 `function_call` 时间戳之差）。
- **疑似压缩**：当相邻两步的上下文 Δ 小于 -2000 时推断标记，**不是官方压缩事件**。
- 解析时会剥离用户文本中的 `<system-reminder>…</system-reminder>` 段，避免把系统注入内容当作对话内容展示。
- 内嵌 JSON 中的 `<` 会被转义为 `\u003c`，防止会话内容里的 `</script>` 提前终止脚本块。

## 隐私与安全

- 仅读取 `~/.workbuddy` 下的 `projects/**/*.jsonl` 与 `workbuddy.db`；不联网、不上传、不写任何文件（报告只写到你用 `-o` 指定的路径）、不安装依赖。
- **生成的 HTML 内嵌完整统计 JSON，包含会话片段**：工具参数 / 结果摘要（截断至 160–260 字符）、模型回答摘要（240 字符）、文件路径与 Bash 命令、错误信息，以及用户消息文本片段（每条截断至 300 字符；该字段当前页面未渲染，但**仍存在于 HTML 源码中**）。因此不要把生成的报告公开或转发给第三方；要分享请分享本仓库 / 技能包，让对方在自己机器上生成自己的报告。`.gitignore` 已默认排除 `wb-context-report.html`、`report.html`、`*-report.html`。
- 实时模式默认只监听 `127.0.0.1`，不要改成 `0.0.0.0` 暴露到局域网或公网。
- 不要为“补全数据”去读取其他用户目录。

## 能力边界

- 不提供内容级 Context Browser：日志不保存每次请求的完整提示词，无法查看提示词原文或系统提示词 diff（只能看到截断的文本片段）。
- 没有多 Agent 协作 / Fleet 视图。
- “疑似压缩”由上下文骤降（Δ < -2000）推断，可能与真实压缩不一致。
- 旧会话若没有 `rawUsage` 则不计入用量；早期日志字段稀疏，部分会话可能只有结构没有数据。
- 积分只展示官方 `credit`，不按模型单价换算人民币。
- 仅在 macOS（Python 3.9）上实际验证；Windows / Linux 未测试，但代码只使用跨平台标准库。

## 许可证

[Apache-2.0](LICENSE)
