---
name: wb-context-lens
display_name: "WorkBuddy 上下文洞察（Context Lens）"
display_name_en: "WorkBuddy Context Lens"
description_zh: "只读本机会话日志，生成上下文组成、Token 用量、缓存命中、积分消耗与使用时间的离线洞察看板，支持静态报告与本地实时模式"
description_en: "Local, read-only insight dashboard for WorkBuddy sessions: context composition, per-step token usage, cache hits, credits and active time"
description: 生成 WorkBuddy 本机使用洞察报告：会话上下文组成、逐步骤 Token 用量、缓存命中率、积分消耗、使用时间统计与每日/热力图看板。用户说 上下文洞察/上下文报告/token 用量/用量统计/会话上下文组成/缓存命中/积分消耗/上下文占用/用了多少 token/使用时间统计/生成用量看板/context lens 时使用。纯本地运行，只读 ~/.workbuddy，不联网、不上传。
version: 1.0.0
license: Apache-2.0
visibility: public
---

# WorkBuddy 上下文洞察（Context Lens）

把本机 `~/.workbuddy` 的会话日志变成单文件离线看板：上下文组成、逐步骤 Token 与缓存命中、积分、使用时间、工具/文件/命令活动。纯 Python 标准库，只读、不联网、不上传。

## 何时用 / 何时不用
- 用：用户问本机 WorkBuddy 的用量、上下文占用、积分、使用时间，或要一份可复用报告/看板。
- 不用：其他机器/账号的数据；按模型单价换算人民币（只给官方 credit）；还原每次请求的提示词原文（见“能力边界”）。

## 快速开始
脚本在本技能目录下（路径相对技能根目录解析）：
- 静态报告：`python3 scripts/gen_report.py -o <输出.html>`
- 本地实时（每次刷新重新解析）：`python3 scripts/gen_report.py --serve --port 8787`
- 可选参数：`--root <目录>`（默认 `~/.workbuddy`）、`--port`、`--host`（禁止改成非回环地址）

## 执行流程（Agent 照做）
1. 选模式：
   - 看一次 / 要文件 → 跑静态命令，输出到工作区（如 `wb-context-report.html`），成功后用 present_files 打开。
   - 要实时 → 后台运行 `--serve --port 8787`（端口占用换 8788 等），用 present_files 打开 `http://127.0.0.1:8787/`，并告诉用户：进程随会话结束会停，重启用同一条命令，终端 Ctrl+C 可停。
2. 校验输出：命令会打印 会话数 / 有用量明细数 / 解析失败数。解析失败 > 0 或结果为空时先排查，不要编造数字。
3. 汇报时至少说明一句已知局限，不要把它说成 dsh-context 的完整等价物。

## 报告包含什么
- 总览：KPI（会话、Token、缓存命中率、积分、步数、工具调用）、每日堆叠柱、8 周热力图、使用时间（活跃天数/跨度/实际耗时/每日柱）、上下文组成汇总、模型与工具分布、会话卡片（使用时间 + 上下文占用条）。
- 会话详情：当前上下文组成（官方快照 vs 模型窗口）、Token 拆分明细、上下文时间线（Total/Delta，标疑似压缩 ▼ 与模型切换 ◆，点柱看步骤）、组成演化、工具/技能/文件/命令活动、逐步明细表。

## 数据口径
- Token / 缓存 / 积分：每条模型调用的 `providerData.rawUsage`（prompt_tokens、completion_tokens、reasoning_tokens、prompt_cache_hit_tokens、credit）。
- 上下文分类：`context-usage` 记录的 `usageByCategory`（systemPrompt / conversation / tools / mcp / skills）；窗口取自 `workbuddy.db` 的 `sessions.context_window` 或 `session_usage.size`。
- 使用时间：按步骤发生时间；实际耗时 = 模型调用耗时(model_calls.duration_ms) + 工具执行耗时(同 callId 的 function_call 与 result 时间差)。

## 能力边界（必须如实告知）
- 无内容级 Context Browser：日志不落盘每次请求的完整提示词，看不了原文和系统提示词 diff。
- 无多 Agent 协作 / Fleet 视图。
- “疑似压缩”由上下文骤降推断，不是官方事件。
- 旧会话缺 rawUsage 的步骤不计用量，部分早期日志记录稀疏。
- 只给官方积分，不换算人民币。
- 仅 macOS 验证，Windows 未测试。

## 隐私与安全
- 只读 `~/.workbuddy`，不联网、不写配置、不装依赖（Python ≥ 3.8）。
- 生成的 HTML 内嵌会话片段（文件路径、命令、回答摘要）：不要上传公开或转发第三方，除非用户明确同意；分享请分享技能本身，而不是报告文件。
- `--serve` 只监听 `127.0.0.1`，不要改成 `0.0.0.0`。
- 不要去读其他用户目录来“补全数据”。

## 排错
- 0 会话：确认 `--root` 路径，确认本机已产生会话日志。
- 报“缺少 __DATA__ 占位符”：`scripts/report_template.html` 缺失或被改坏。
- db 读取告警：`workbuddy.db` 被占用时自动降级/跳过，不影响日志部分统计。
- 页面空白：重新生成；不要手改生成的 HTML 里的内嵌 JSON。

## 文件
- `scripts/gen_report.py`：解析与生成入口
- `scripts/report_template.html`：页面模板（`__DATA__` / `__LIVE__` 占位符）
