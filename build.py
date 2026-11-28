"""把 web/index.html 與 prompt.txt 內嵌進 Worker，產生 dist/worker.js（可直接貼到 Cloudflare 後台）。"""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


src = read("worker", "worker.template.js")
src = src.replace("__HTML__", json.dumps(read("web", "index.html")), 1)
src = src.replace("__PROMPT__", json.dumps(read("prompt.txt")), 1)
os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
out = os.path.join(ROOT, "dist", "worker.js")
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)
print(f"已產生 {out}（{len(src):,} 字元）")
