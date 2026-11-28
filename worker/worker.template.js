// 拖延症拆彈器 — Cloudflare Worker
// 由 build.py 產生 dist/worker.js（把 web/index.html 與 prompt.txt 內嵌進來）。
// 必要密鑰：ANTHROPIC_API_KEY。可選變數：MODEL（預設 claude-sonnet-5-5）、EFFORT（預設 low）。
// 直接用 fetch 呼叫 Claude API：這個 Worker 是貼在 Cloudflare 後台的單一檔案，無法安裝 npm 套件。

const HTML = __HTML__;
const PROMPT = __PROMPT__;

const API_URL = "https://api.anthropic.com/v1/messages";
const DEFAULT_MODEL = "claude-sonnet-5-5";
const DEFAULT_EFFORT = "low";
const MAX_TASK = 200;
const LEVELS = { normal: "正常一點", absurd: "荒謬", crazy: "完全瘋掉" };

const STEP_SCHEMA = {
  type: "object",
  properties: {
    action: { type: "string" },
    seconds: { type: "integer" },
    done_line: { type: "string" },
  },
  required: ["action", "seconds", "done_line"],
  additionalProperties: false,
};
const BOMB_SCHEMA = {
  type: "object",
  properties: {
    bomb_name: { type: "string" },
    danger: { type: "integer", enum: [1, 2, 3, 4, 5] },
    subtitle: { type: "string" },
    steps: { type: "array", items: STEP_SCHEMA },
    title: { type: "string" },
  },
  required: ["bomb_name", "danger", "subtitle", "steps", "title"],
  additionalProperties: false,
};
const SPLIT_SCHEMA = {
  type: "object",
  properties: { steps: { type: "array", items: STEP_SCHEMA } },
  required: ["steps"],
  additionalProperties: false,
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && (url.pathname === "/" || url.pathname === "/index.html")) {
      return new Response(HTML, { headers: { "content-type": "text/html; charset=utf-8" } });
    }
    if (request.method === "POST" && (url.pathname === "/api/defuse" || url.pathname === "/api/split")) {
      try {
        const payload = await request.json();
        const result = url.pathname === "/api/defuse" ? await defuse(payload, env) : await split(payload, env);
        return json(result);
      } catch (e) {
        return json({ error: "伺服器錯誤：" + (e && e.message ? e.message : String(e)) }, 500);
      }
    }
    return new Response("Not found", { status: 404 });
  },
};

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

function readInput(payload) {
  const task = typeof payload.task === "string" ? payload.task.trim() : "";
  const level = LEVELS[payload.level] ? payload.level : "absurd";
  if (!task) return { error: "先告訴我你在拖什麼事吧！" };
  if (task.length > MAX_TASK) return { error: `寫短一點就好（${MAX_TASK} 字以內），炸彈不用那麼大顆。` };
  return { task, level };
}

function cleanSteps(steps, max) {
  return (Array.isArray(steps) ? steps : [])
    .filter((s) => s && typeof s.action === "string" && s.action.trim())
    .slice(0, max)
    .map((s) => ({
      action: s.action.trim(),
      seconds: Math.max(10, Math.min(120, Math.round(Number(s.seconds) || 60))),
      done_line: typeof s.done_line === "string" ? s.done_line.trim() : "",
    }));
}

async function defuse(payload, env) {
  const input = readInput(payload);
  if (input.error) return input;
  const text = `【製造炸彈】\n荒謬程度：${LEVELS[input.level]}\n我一直拖著沒做的事：\n<<<\n${input.task}\n>>>`;
  const r = await callClaude(env, text, BOMB_SCHEMA);
  if (r.error) return r;
  const steps = cleanSteps(r.data.steps, 7);
  if (steps.length < 2) return { error: "AI 組裝炸彈失敗了，請再按一次。" };
  return {
    model: r.model,
    bomb: {
      bomb_name: String(r.data.bomb_name || "神秘定時炸彈"),
      danger: Math.max(1, Math.min(5, Number(r.data.danger) || 3)),
      subtitle: String(r.data.subtitle || ""),
      steps,
      title: String(r.data.title || "拆彈專家"),
    },
  };
}

async function split(payload, env) {
  const input = readInput(payload);
  if (input.error) return input;
  const step = typeof payload.step === "string" ? payload.step.trim().slice(0, 300) : "";
  if (!step) return { error: "不知道你卡在哪一步。" };
  const text = `【我卡住了】\n荒謬程度：${LEVELS[input.level]}\n原本要做的事：${input.task}\n我卡住的這一步：\n<<<\n${step}\n>>>`;
  const r = await callClaude(env, text, SPLIT_SCHEMA);
  if (r.error) return r;
  const steps = cleanSteps(r.data.steps, 3);
  if (!steps.length) return { error: "AI 拆不動這一步，請再按一次。" };
  return { model: r.model, steps };
}

async function callClaude(env, userText, schema) {
  if (!env.ANTHROPIC_API_KEY) return { error: "伺服器尚未設定 ANTHROPIC_API_KEY。" };
  const model = env.MODEL || DEFAULT_MODEL;
  const body = {
    model,
    max_tokens: 8000,
    system: PROMPT,
    messages: [{ role: "user", content: userText }],
    output_config: {
      effort: env.EFFORT || DEFAULT_EFFORT,
      format: { type: "json_schema", schema },
    },
    fallbacks: "default", // 安全分類器誤擋時，自動改由其他模型接手
  };
  const res = await fetch(API_URL, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-api-key": env.ANTHROPIC_API_KEY,
      "anthropic-version": "2026-10-21",
      "anthropic-beta": "server-side-fallback-2026-07-01",
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = await res.text();
    console.log("Claude API error", res.status, detail.slice(0, 500));
    if (res.status === 429 || res.status === 529 || res.status >= 500) {
      return { error: "AI 教官目前太忙了，請等幾秒再按一次。" };
    }
    return { error: `AI 服務回應錯誤（${res.status}）` };
  }
  const data = await res.json();
  if (data.stop_reason === "refusal") return { error: "AI 不想拆這顆炸彈，換一件事試試看？" };
  if (data.stop_reason === "max_tokens") return { error: "炸彈太大顆，AI 沒組裝完，請再按一次。" };
  const text = (data.content || []).filter((b) => b.type === "text").map((b) => b.text).join("");
  try {
    return { model: data.model || model, data: JSON.parse(text) };
  } catch {
    return { error: "AI 回覆的格式有誤，請再按一次。" };
  }
}
