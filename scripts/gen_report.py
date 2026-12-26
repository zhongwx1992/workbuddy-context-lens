#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WorkBuddy Context Lens
读取本机 ~/.workbuddy 的会话日志(projects/**/*.jsonl)与 workbuddy.db(只读),
生成单文件离线 HTML 上下文/用量洞察看板。零第三方依赖,不联网,不上传。

用法: python3 gen_report.py [--root ~/.workbuddy] [-o wb-context-report.html]
"""
import argparse
import glob
import json
import os
import re
import sqlite3
import sys
import time

REM_RE = re.compile(r"<system-reminder[\s\S]*?</system-reminder>", re.I)


def strip_rem(t: str) -> str:
    return REM_RE.sub("", t or "").strip()


def compact(s: str, n: int) -> str:
    s = (s or "").replace("\r", " ").replace("\n", " ⏎ ")
    return s if len(s) <= n else s[: n - 1] + "…"


def to_int(v, default=0):
    try:
        return int(v)
    except Exception:
        return default


def to_float(v, default=0.0):
    try:
        return float(v)
    except Exception:
        return default


def load_workbuddy_db(root):
    """只读打开 workbuddy.db。WAL 模式下只读 URI 可能遇到无权限/锁,失败则降级。"""
    db_path = os.path.join(root, "workbuddy.db")
    sessions, usage = {}, {}
    if not os.path.exists(db_path):
        return sessions, usage
    for uri in ("file:%s?mode=ro" % db_path, "file:%s?mode=ro&immutable=1" % db_path):
        try:
            con = sqlite3.connect(uri, uri=True)
            con.row_factory = sqlite3.Row
            for r in con.execute(
                "select id,title,custom_title,cwd,created_at,updated_at,model,context_window from sessions"
            ):
                sessions[r["id"]] = {
                    "title": r["custom_title"] or r["title"] or "",
                    "cwd": r["cwd"] or "",
                    "created": r["created_at"],
                    "updated": r["updated_at"],
                    "model": r["model"] or "",
                    "window": r["context_window"],
                }
            for r in con.execute("select session_id,used,size,updated_at,credit_json from session_usage"):
                try:
                    cj = json.loads(r["credit_json"] or "{}")
                except Exception:
                    cj = {}
                usage[r["session_id"]] = {
                    "used": r["used"],
                    "size": r["size"],
                    "credits": cj if isinstance(cj, dict) else {},
                }
            con.close()
            break
        except Exception as e:  # noqa: BLE001
            print("[warn] 读取 workbuddy.db 失败(%s),尝试下一种方式" % e, file=sys.stderr)
    return sessions, usage


def prog_of(cmd: str) -> str:
    c = (cmd or "").strip().split("\n")[0].strip()
    while True:
        m = re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S+\s+", c)
        if not m:
            break
        c = c[m.end():]
    if not c:
        return "?"
    tok = c.split()[0].strip("\"'")
    return os.path.basename(tok) or "?"


def tool_meta(name, args):
    """返回 (detail, file_path, prog)。args 已解析为 dict。"""
    def g(*keys):
        for k in keys:
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return v
        return ""

    if name in ("Read", "Write", "Edit", "view_file", "create_file", "str_replace_editor"):
        p = g("file_path", "path", "filePath")
        return compact(p, 260), p, ""
    if name == "ViewImage":
        p = g("image_path", "path", "file_path")
        return compact(p, 260), p, ""
    if name == "Bash":
        c = g("command", "cmd")
        return compact(c, 220), "", prog_of(c)
    if name == "WebFetch":
        return compact(g("url"), 220), "", ""
    if name == "WebSearch":
        return compact(g("query"), 220), "", ""
    if name == "Skill":
        return compact(g("skill", "name"), 120), "", ""
    if name == "present_files":
        fl = args.get("files")
        if isinstance(fl, list):
            return compact(", ".join(str(x) for x in fl[:3]), 200), "", ""
    if name == "Glob":
        return compact(g("pattern"), 160), "", ""
    if name == "Grep":
        return compact(g("pattern"), 160), "", ""
    try:
        return compact(json.dumps(args, ensure_ascii=False), 160), "", ""
    except Exception:
        return "", "", ""


def parse_session_file(path, db_rows, db_usage):
    sid = os.path.splitext(os.path.basename(path))[0]
    steps, ctx, turns, files, warnings = [], [], [], [], []
    turn = 0
    req_turn = {}
    call_results = {}
    title, cwd, last_ts = "", "", 0
    first_ts = None
    model_last = ""
    prompts = []

    try:
        fh = open(path, "r", encoding="utf-8", errors="ignore")
    except Exception as e:  # noqa: BLE001
        return None
    with fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            if not isinstance(o, dict):
                continue
            t = o.get("type")
            ts = to_int(o.get("timestamp"))
            if ts:
                last_ts = max(last_ts, ts)
                first_ts = ts if first_ts is None else min(first_ts, ts)
            if o.get("cwd"):
                cwd = o["cwd"]
            pd = o.get("providerData") or {}
            rid = pd.get("conversationRequestId") or ""

            if t == "ai-title":
                if o.get("aiTitle"):
                    title = o["aiTitle"]
            elif t == "message" and o.get("role") == "user":
                if pd.get("startsNewUserRequest") or (rid and rid not in req_turn):
                    turn += 1
                    req_turn[rid] = turn
                txt = " ".join(
                    c.get("text", "")
                    for c in (o.get("content") or [])
                    if isinstance(c, dict) and c.get("type") in ("input_text", "text")
                )
                txt = strip_rem(txt)
                if txt:
                    prompts.append({"turn": turn, "ts": ts, "text": compact(txt, 300)})
            elif t == "function_call":
                name = o.get("name") or "?"
                raw_args = o.get("arguments")
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                except Exception:
                    args = {"_raw": raw_args}
                if not isinstance(args, dict):
                    args = {"_raw": args}
                ru = pd.get("rawUsage")
                if ru:
                    det = ru.get("prompt_tokens_details") or {}
                    cache_hit = max(
                        to_int(ru.get("prompt_cache_hit_tokens")),
                        to_int(det.get("cached_tokens")),
                        to_int(ru.get("cache_read_input_tokens")),
                    )
                    detail, fpath, prog = tool_meta(name, args)
                    mc = (ru.get("model_calls") or [{}])[0] or {}
                    step = {
                        "ts": ts,
                        "turn": req_turn.get(rid, 0),
                        "kind": "tool",
                        "tool": name,
                        "detail": detail,
                        "prog": prog if name == "Bash" else "",
                        "model": pd.get("model") or "",
                        "prompt": to_int(ru.get("prompt_tokens")),
                        "comp": to_int(ru.get("completion_tokens")),
                        "think": to_int((ru.get("completion_tokens_details") or {}).get("reasoning_tokens"))
                        or to_int(ru.get("completion_thinking_tokens")),
                        "hit": cache_hit,
                        "credit": round(to_float(ru.get("credit")), 4),
                        "orig": round(to_float(ru.get("original_credit")), 4),
                        "dur": to_int(mc.get("duration_ms")),
                        "ttft": to_int(mc.get("time_to_first_token_ms")),
                        "callId": o.get("callId") or "",
                        "tdur": 0,
                        "ok": None,
                        "err": "",
                        "seq": to_int(pd.get("stepSeq")),
                    }
                    steps.append(step)
                    if fpath:
                        files.append({"ts": ts, "kind": name, "path": fpath})
                    model_last = step["model"] or model_last
            elif t == "function_call_result":
                cid = o.get("callId") or ""
                out = o.get("output") or {}
                text = out.get("text", "") if isinstance(out, dict) else str(out)
                is_err = bool(out.get("is_error")) if isinstance(out, dict) else False
                status = o.get("status") or ""
                bad = is_err or status not in ("completed", "", "success") or text.lstrip()[:6].lower().startswith("error")
                call_results[cid] = {"ok": not bad, "err": compact(text, 160) if bad else "", "ts": ts}
            elif t == "message" and o.get("role") == "assistant":
                ru = pd.get("rawUsage")
                if ru:
                    det = ru.get("prompt_tokens_details") or {}
                    cache_hit = max(
                        to_int(ru.get("prompt_cache_hit_tokens")),
                        to_int(det.get("cached_tokens")),
                        to_int(ru.get("cache_read_input_tokens")),
                    )
                    txt = " ".join(
                        c.get("text", "")
                        for c in (o.get("content") or [])
                        if isinstance(c, dict) and c.get("type") in ("input_text", "text")
                    )
                    txt = strip_rem(txt)
                    mc = (ru.get("model_calls") or [{}])[0] or {}
                    step = {
                        "ts": ts,
                        "turn": req_turn.get(rid, 0),
                        "kind": "answer",
                        "tool": "回答",
                        "detail": compact(txt, 240),
                        "model": pd.get("model") or "",
                        "prompt": to_int(ru.get("prompt_tokens")),
                        "comp": to_int(ru.get("completion_tokens")),
                        "think": to_int((ru.get("completion_tokens_details") or {}).get("reasoning_tokens"))
                        or to_int(ru.get("completion_thinking_tokens")),
                        "hit": cache_hit,
                        "credit": round(to_float(ru.get("credit")), 4),
                        "orig": round(to_float(ru.get("original_credit")), 4),
                        "dur": to_int(mc.get("duration_ms")),
                        "ttft": to_int(mc.get("time_to_first_token_ms")),
                        "callId": "",
                        "tdur": 0,
                        "ok": True,
                        "err": "",
                        "seq": to_int(pd.get("stepSeq")),
                    }
                    steps.append(step)
                    model_last = step["model"] or model_last
            elif t == "context-usage":
                cats = o.get("usageByCategory") or {}
                if isinstance(cats, dict):
                    ctx.append(
                        {
                            "ts": ts,
                            "total": to_int(o.get("contextTokens")),
                            "systemPrompt": to_int(cats.get("systemPrompt")),
                            "conversation": to_int(cats.get("conversation")),
                            "tools": to_int(cats.get("tools")),
                            "mcp": to_int(cats.get("mcp")),
                            "skills": to_int(cats.get("skills")),
                        }
                    )

    for s in steps:
        if s["kind"] == "tool" and s["callId"] in call_results:
            r = call_results[s["callId"]]
            s["ok"], s["err"] = r["ok"], r["err"]
            if r.get("ts") and s["ts"] and r["ts"] >= s["ts"]:
                s["tdur"] = r["ts"] - s["ts"]

    steps.sort(key=lambda s: (s["ts"], s["seq"]))
    ctx.sort(key=lambda c: c["ts"])

    db = db_rows.get(sid, {})
    us = db_usage.get(sid, {})
    if not title:
        title = db.get("title") or ""
    if not cwd:
        cwd = db.get("cwd") or ""
    window = to_int(db.get("window")) or to_int(us.get("size")) or 0
    used = ctx[-1]["total"] if ctx else (steps[-1]["prompt"] if steps else 0)

    # turn -> credit (from db credit_json; keyed by conversationRequestId)
    turn_credit = {}
    for rq, c in (us.get("credits") or {}).items():
        tn = req_turn.get(rq)
        if tn:
            turn_credit[tn] = round(to_float(c), 4)

    return {
        "id": sid,
        "title": title,
        "cwd": cwd,
        "created": to_int(db.get("created")) or (first_ts or 0),
        "updated": last_ts or to_int(db.get("updated")),
        "model": model_last or db.get("model") or "",
        "window": window,
        "used": used,
        "turns": turn,
        "steps": steps,
        "ctx": ctx,
        "prompts": prompts,
        "files": files,
        "turnCredit": turn_credit,
        "hasUsage": bool(steps),
    }


def build_report(root, template_path, live=False):
    """解析本机日志,返回 (html, data)。每次调用都重新扫描磁盘。"""
    db_rows, db_usage = load_workbuddy_db(root)
    files = sorted(glob.glob(os.path.join(root, "projects", "**", "*.jsonl"), recursive=True))
    sessions, failed, no_usage = [], 0, 0
    for f in files:
        s = parse_session_file(f, db_rows, db_usage)
        if not s:
            failed += 1
            continue
        if not s["steps"]:
            no_usage += 1
        sessions.append(s)

    sessions.sort(key=lambda s: s["updated"], reverse=True)
    data = {
        "generatedAt": int(time.time() * 1000),
        "root": root,
        "stats": {
            "logFiles": len(files),
            "sessions": len(sessions),
            "sessionsWithUsage": sum(1 for s in sessions if s["steps"]),
            "sessionsWithoutUsage": no_usage,
            "parseFailed": failed,
        },
        "sessions": sessions,
    }
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # 防止内嵌 JSON 里的 </script>、<!-- 提前终止 <script> 块(替换为等价的 JSON 转义)
    raw = raw.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    with open(template_path, "r", encoding="utf-8") as fh:
        tpl = fh.read()
    if "__DATA__" not in tpl:
        raise SystemExit("template 缺少 __DATA__ 占位符")
    html = tpl.replace("__LIVE__", "true" if live else "false", 1).replace("__DATA__", raw, 1)
    return html, data


def serve_realtime(root, template_path, host="127.0.0.1", port=8787):
    """本地实时模式:每个 HTTP 请求都重新解析日志并返回最新页面。只监听回环地址。"""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        server_version = "WbContextLens/1.0"

        def _send(self, code, body, ctype="text/html; charset=utf-8"):
            b = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path not in ("/", "/index.html", "/wb-context-report.html"):
                self._send(404, "404 not found: 只提供 / 或 /wb-context-report.html", "text/plain; charset=utf-8")
                return
            t0 = time.time()
            try:
                html, data = build_report(root, template_path, live=True)
                self._send(200, html)
                st = data["stats"]
                print("[%s] GET %s -> 200 (%.2fs) 会话 %d / 日志 %d"
                      % (time.strftime("%H:%M:%S"), path, time.time() - t0, st["sessions"], st["logFiles"]), flush=True)
            except Exception as e:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                self._send(500, "生成失败: %s" % e, "text/plain; charset=utf-8")

        def log_message(self, fmt, *a):  # 静默默认 access log,改用 do_GET 里的精简输出
            pass

    srv = ThreadingHTTPServer((host, port), Handler)
    print("WorkBuddy Context Lens 实时模式已启动: http://%s:%d/  (每次刷新重新解析日志; Ctrl+C 停止)" % (host, port), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        srv.server_close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/.workbuddy"))
    ap.add_argument("-o", "--out", default="wb-context-report.html")
    ap.add_argument("--template", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "report_template.html"))
    ap.add_argument("--serve", action="store_true", help="启动本地实时服务,每次访问重新解析日志")
    ap.add_argument("--host", default="127.0.0.1", help="实时模式监听地址(默认仅本机回环)")
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args()

    if args.serve:
        serve_realtime(args.root, args.template, args.host, args.port)
        return

    html, data = build_report(args.root, args.template)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(html)
    st = data["stats"]
    print(
        "已生成 %s (%.1f KB) | 日志 %d 个, 会话 %d 个, 其中 %d 个有用量明细, %d 个仅结构无用量, 解析失败 %d"
        % (args.out, len(html.encode()) / 1024, st["logFiles"], st["sessions"],
           st["sessionsWithUsage"], st["sessionsWithoutUsage"], st["parseFailed"])
    )


if __name__ == "__main__":
    main()
