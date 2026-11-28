"""本機測試伺服器：行為與 Cloudflare Worker 相同（只用 Python 標準函式庫）。

用法：
  1. 在同資料夾的 .env 加一行：ANTHROPIC_API_KEY=你的金鑰
  2. python dev_server.py
  3. 打開 http://localhost:8788

說明：直接用 HTTP 呼叫 Claude API，是為了和 Worker（無法裝套件）保持一模一樣的請求內容。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 8788
API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"
DEFAULT_EFFORT = "low"
MAX_TASK = 200
LEVELS = {"normal": "正常一點", "absurd": "荒謬", "crazy": "完全瘋掉"}

STEP_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string"},
        "seconds": {"type": "integer"},
        "done_line": {"type": "string"},
    },
    "required": ["action", "seconds", "done_line"],
    "additionalProperties": False,
}
BOMB_SCHEMA = {
    "type": "object",
    "properties": {
        "bomb_name": {"type": "string"},
        "danger": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "subtitle": {"type": "string"},
        "steps": {"type": "array", "items": STEP_SCHEMA},
        "title": {"type": "string"},
    },
    "required": ["bomb_name", "danger", "subtitle", "steps", "title"],
    "additionalProperties": False,
}
SPLIT_SCHEMA = {
    "type": "object",
    "properties": {"steps": {"type": "array", "items": STEP_SCHEMA}},
    "required": ["steps"],
    "additionalProperties": False,
}

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass


def load_env():
    env = dict(os.environ)
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def read_input(payload):
    task = payload.get("task") if isinstance(payload.get("task"), str) else ""
    task = task.strip()
    level = payload.get("level") if payload.get("level") in LEVELS else "absurd"
    if not task:
        return {"error": "先告訴我你在拖什麼事吧！"}
    if len(task) > MAX_TASK:
        return {"error": f"寫短一點就好（{MAX_TASK} 字以內），炸彈不用那麼大顆。"}
    return {"task": task, "level": level}


def clean_steps(steps, limit):
    out = []
    for s in steps if isinstance(steps, list) else []:
        if not isinstance(s, dict) or not isinstance(s.get("action"), str) or not s["action"].strip():
            continue
        try:
            sec = round(float(s.get("seconds") or 60))
        except (TypeError, ValueError):
            sec = 60
        out.append({
            "action": s["action"].strip(),
            "seconds": max(10, min(120, sec)),
            "done_line": s.get("done_line").strip() if isinstance(s.get("done_line"), str) else "",
        })
    return out[:limit]


def call_claude(env, user_text, schema):
    key = env.get("ANTHROPIC_API_KEY")
    if not key:
        return {"error": "伺服器尚未設定 ANTHROPIC_API_KEY。"}
    model = env.get("MODEL") or DEFAULT_MODEL
    body = {
        "model": model,
        "max_tokens": 8000,
        "system": read("prompt.txt"),
        "messages": [{"role": "user", "content": user_text}],
        "output_config": {
            "effort": env.get("EFFORT") or DEFAULT_EFFORT,
            "format": {"type": "json_schema", "schema": schema},
        },
        "fallbacks": "default",
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2026-10-21",
            "anthropic-beta": "server-side-fallback-2026-07-01",
        },
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120) as res:
            data = json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print("Claude API error", e.code, e.read().decode("utf-8", "replace")[:500])
        if e.code in (429, 529) or e.code >= 500:
            return {"error": "AI 教官目前太忙了，請等幾秒再按一次。"}
        return {"error": f"AI 服務回應錯誤（{e.code}）"}

    usage = data.get("usage") or {}
    print(f"[{data.get('model')}] {time.time() - t0:.1f}s stop={data.get('stop_reason')} "
          f"in={usage.get('input_tokens')} out={usage.get('output_tokens')}")
    if data.get("stop_reason") == "refusal":
        return {"error": "AI 不想拆這顆炸彈，換一件事試試看？"}
    if data.get("stop_reason") == "max_tokens":
        return {"error": "炸彈太大顆，AI 沒組裝完，請再按一次。"}
    text = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
    try:
        return {"model": data.get("model") or model, "data": json.loads(text)}
    except ValueError:
        return {"error": "AI 回覆的格式有誤，請再按一次。"}


def defuse(payload, env):
    inp = read_input(payload)
    if "error" in inp:
        return inp
    text = f"【製造炸彈】\n荒謬程度：{LEVELS[inp['level']]}\n我一直拖著沒做的事：\n<<<\n{inp['task']}\n>>>"
    r = call_claude(env, text, BOMB_SCHEMA)
    if "error" in r:
        return r
    d = r["data"]
    steps = clean_steps(d.get("steps"), 7)
    if len(steps) < 2:
        return {"error": "AI 組裝炸彈失敗了，請再按一次。"}
    try:
        danger = max(1, min(5, int(d.get("danger") or 3)))
    except (TypeError, ValueError):
        danger = 3
    return {
        "model": r["model"],
        "bomb": {
            "bomb_name": str(d.get("bomb_name") or "神秘定時炸彈"),
            "danger": danger,
            "subtitle": str(d.get("subtitle") or ""),
            "steps": steps,
            "title": str(d.get("title") or "拆彈專家"),
        },
    }


def split(payload, env):
    inp = read_input(payload)
    if "error" in inp:
        return inp
    step = payload.get("step").strip()[:300] if isinstance(payload.get("step"), str) else ""
    if not step:
        return {"error": "不知道你卡在哪一步。"}
    text = (f"【我卡住了】\n荒謬程度：{LEVELS[inp['level']]}\n原本要做的事：{inp['task']}\n"
            f"我卡住的這一步：\n<<<\n{step}\n>>>")
    r = call_claude(env, text, SPLIT_SCHEMA)
    if "error" in r:
        return r
    steps = clean_steps(r["data"].get("steps"), 3)
    if not steps:
        return {"error": "AI 拆不動這一步，請再按一次。"}
    return {"model": r["model"], "steps": steps}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, ctype, body):
        self.send_response(status)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?", 1)[0] in ("/", "/index.html"):
            self._send(200, "text/html; charset=utf-8", read(os.path.join("web", "index.html")).encode("utf-8"))
        else:
            self._send(404, "text/plain", b"Not found")

    def do_POST(self):
        routes = {"/api/defuse": defuse, "/api/split": split}
        if self.path not in routes:
            return self._send(404, "text/plain", b"Not found")
        try:
            n = int(self.headers.get("content-length", 0))
            payload = json.loads(self.rfile.read(n).decode("utf-8"))
            result = routes[self.path](payload, load_env())
            status = 200
        except Exception as e:  # noqa: BLE001
            result, status = {"error": f"伺服器錯誤：{e}"}, 500
        self._send(status, "application/json; charset=utf-8", json.dumps(result, ensure_ascii=False).encode("utf-8"))

    def log_message(self, fmt, *args):  # 只印 API 請求，不印每次載入網頁
        if "/api/" in (args[0] if args else ""):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    print(f"拖延症拆彈器 本機伺服器：http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
