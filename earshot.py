# /// script
# requires-python = ">=3.11"
# dependencies = ["anthropic>=0.40", "httpx>=0.27"]
# ///
"""Earshot: social listening you text on iMessage.

Keiki owns the iMessage line and hands each conversation turn to this worker
(inbox mode, long-poll). Claude reads the turn and calls Monid's free social
endpoints (Reddit, YouTube, TikTok) as tools, then texts back one reply.

Run:  uv run earshot.py            # serve the Keiki inbox
      uv run earshot.py --ask "..." # one question in the terminal, no phone
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
import httpx

KEIKI = "https://onkeiki.com"
MONID = "https://api.monid.ai"
MODEL = "claude-sonnet-5-5"  # override with EARSHOT_MODEL
MAX_STEPS = 8


def load_env() -> None:
    for line in (Path(__file__).parent / ".env").read_text().splitlines() if (Path(__file__).parent / ".env").exists() else []:
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))


def log(*parts) -> None:
    print(time.strftime("%H:%M:%S"), *parts, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- Monid tools
# Each tool maps to one free Monid endpoint. Results are trimmed to the fields
# a summary needs, so the model reads fewer tokens and cannot quote a field
# that was not there.

TOOLS = {
    "search_reddit": {
        "endpoint": "/free/reddit/search",
        "description": "Search recent Reddit posts. Returns title, subreddit, upvotes, comment count, date and url.",
        "params": {"query": "string", "within": "one of: today, this-week, this-month, this-year"},
        "body": lambda a: {"query": a["query"], "limit": 10, "postedWithin": a.get("within", "this-week")},
        "items": "posts",
        "keep": ("title", "subreddit", "likes", "comments", "postedAt", "url", "text"),
    },
    "reddit_comments": {
        "endpoint": "/free/reddit/comments",
        "description": "Read the top comments of one Reddit post (pass its url).",
        "params": {"post": "string"},
        "body": lambda a: {"post": a["post"], "limit": 10},
        "items": "comments",
        "keep": ("text", "likes", "author"),
    },
    "search_youtube": {
        "endpoint": "/free/youtube/search",
        "description": "Search YouTube videos. Returns title, channel, views, likes, comment count, date and url.",
        "params": {"query": "string"},
        "body": lambda a: {"query": a["query"], "limit": 10},
        "items": "videos",
        "keep": ("title", "channel", "views", "likes", "comments", "postedAt", "url"),
    },
    "youtube_comments": {
        "endpoint": "/free/youtube/comments",
        "description": "Read top comments of one YouTube video (pass its url).",
        "params": {"video": "string"},
        "body": lambda a: {"video": a["video"], "limit": 10},
        "items": "comments",
        "keep": ("text", "likes"),
    },
    "search_tiktok": {
        "endpoint": "/free/tiktok/search",
        "description": "Search TikTok videos. Returns caption, creator, views, likes, shares, date and url.",
        "params": {"query": "string"},
        "body": lambda a: {"query": a["query"], "limit": 10},
        "items": "videos",
        "keep": ("text", "author", "views", "likes", "shares", "comments", "postedAt", "url"),
    },
    "tiktok_comments": {
        "endpoint": "/free/tiktok/comments",
        "description": "Read top comments of one TikTok video (pass its url).",
        "params": {"video": "string"},
        "body": lambda a: {"video": a["video"], "limit": 10},
        "items": "comments",
        "keep": ("text", "likes"),
    },
}


def tool_specs() -> list[dict]:
    specs = []
    for name, t in TOOLS.items():
        props = {}
        for p, kind in t["params"].items():
            props[p] = {"type": "string", "description": kind}
        required = [p for p in t["params"] if p != "within"]
        specs.append({"name": name, "description": t["description"],
                      "input_schema": {"type": "object", "properties": props, "required": required}})
    return specs


def slim(value, keep) -> dict:
    out = {}
    for k in keep:
        v = value.get(k)
        if v in (None, "", []):
            continue
        if isinstance(v, dict):  # author / channel objects
            v = v.get("handle") or v.get("name") or v.get("displayName")
        if isinstance(v, str) and len(v) > 400:
            v = v[:400] + "..."
        out[k] = v
    return out


def monid(name: str, args: dict) -> str:
    t = TOOLS[name]
    payload = {"provider": "sft", "endpoint": t["endpoint"], "input": {"body": t["body"](args)}}
    headers = {"Authorization": f"Bearer {os.environ['MONID_API_KEY']}"}
    try:
        r = httpx.post(f"{MONID}/v1/run", json=payload, headers=headers, timeout=90)
        data = r.json()
        while data.get("status") not in ("COMPLETED", "FAILED") and data.get("runId"):
            time.sleep(2)
            data = httpx.get(f"{MONID}/v1/runs/{data['runId']}", headers=headers, timeout=30).json()
    except (httpx.HTTPError, ValueError) as e:
        return json.dumps({"error": f"lookup failed: {type(e).__name__}"})
    if r.status_code >= 400 and r.status_code != 402:
        return json.dumps({"error": f"lookup refused ({r.status_code}): {str(data.get('message') or data.get('error'))[:200]}"})
    if r.status_code == 402:
        return json.dumps({"error": "free limit reached for today"})
    prov = data.get("providerResponse") or {}
    if data.get("status") == "FAILED" or prov.get("httpStatus", 200) >= 400:
        return json.dumps({"found": False, "status": prov.get("httpStatus")})
    items = (data.get("output") or {}).get(t["items"]) or []
    return json.dumps({"found": bool(items), "results": [slim(i, t["keep"]) for i in items]}, ensure_ascii=False)


# ---------------------------------------------------------------- the agent

SYSTEM = """You are Earshot, a social listening analyst people text on iMessage.
You replace tools like Brand24 and Mention: someone names a brand, product, person or topic and
you tell them what people are actually saying about it right now on Reddit, YouTube and TikTok.

How to work:
- Look before you answer. For a new topic, search all three platforms in the same step,
  using the plain name as the query ("notion", not "Notion app review 2026").
- If a search comes back empty or thin, try once more with a wider window (this-month) or a
  simpler query before saying there is nothing.
- When asked why people feel a certain way, open the top post or video and read its comments.
- For "X vs Y", search both and compare volume, engagement and mood.
- Only state what the results show. Never invent posts, numbers or quotes. If a platform has
  nothing, say so in a few words.

How to text back:
- This is iMessage. Plain text only: no markdown, no bullets with *, no headers, no bold.
- Keep it under about 900 characters. Short lines. Lowercase-casual is fine, emoji at most one.
- Lead with the mood in one line (for example: mostly positive, a loud minority angry about pricing).
- Then 2-4 short lines of what people are saying, each with a concrete number
  (upvotes, views, comments) and where it came from.
- End with at most two links, the ones worth opening. No sign-off, no "let me know".
"""


def run_agent(client: anthropic.Anthropic, messages: list[dict], on_step=None) -> str:
    for step in range(MAX_STEPS):
        resp = client.messages.create(model=os.environ.get("EARSHOT_MODEL", MODEL), max_tokens=1500, system=SYSTEM,
                                      tools=tool_specs(), messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        calls = [b for b in resp.content if b.type == "tool_use"]
        if not calls:
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        for c in calls:
            log("tool", c.name, json.dumps(c.input, ensure_ascii=False))
        if on_step:
            on_step()
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda c: monid(c.name, c.input), calls))
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": c.id, "content": r} for c, r in zip(calls, results)]})
    return "that one took too many lookups. try a narrower question?"


# ---------------------------------------------------------------- Keiki inbox

def to_claude(turn: dict) -> list[dict]:
    """Keiki history + new messages -> alternating Claude turns."""
    msgs: list[dict] = []

    def add(role, text):
        if not text:
            return
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + text
        else:
            msgs.append({"role": role, "content": text})

    for h in turn.get("history") or []:
        role = "assistant" if h.get("role") in ("assistant", "agent", "outbound") or h.get("direction") == "outbound" else "user"
        add(role, h.get("content") or h.get("text"))
    note = turn.get("instructions")
    new = "\n".join(m.get("content") or m.get("text") or "" for m in turn.get("messages") or [])
    add("user", (f"[platform notes]\n{note}\n\n" if note else "") + new)
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


JOIN_CODE = re.compile(r"K-[A-Z0-9]{4,10}", re.I)
HELLO = ("hey, it's earshot. text me any brand, product or person and i'll tell you what "
         "reddit, youtube and tiktok are saying about it right now. no dashboard, no $99/mo.")


def serve() -> None:
    client = anthropic.Anthropic()
    key = os.environ["KEIKI_API_KEY"]
    http = httpx.Client(timeout=40)
    log("earshot listening on Keiki inbox")
    while True:
        try:
            r = http.get(f"{KEIKI}/api/v1/harness/inbox/next", params={"wait": 25},
                         headers={"Authorization": f"Bearer {key}"})
        except httpx.HTTPError as e:
            log("poll error", type(e).__name__)
            time.sleep(3)
            continue
        if r.status_code in (401, 403):
            sys.exit(f"keiki refused the key: {r.status_code} {r.text[:200]}")
        if r.status_code != 200:
            log("poll", r.status_code, r.text[:200])
            time.sleep(3)
            continue
        turn = r.json().get("turn")
        if not turn:
            continue
        handle(client, http, turn)


def handle(client, http, turn) -> None:
    base = turn["keiki"]["turnUrl"]
    auth = {"Authorization": f"Bearer {turn['turnToken']}"}
    turn_id = turn.get("turnId") or turn.get("id") or base.rstrip("/").rsplit("/", 1)[-1]
    Path(os.environ.get("EARSHOT_LOG", "turns")).mkdir(exist_ok=True)
    (Path(os.environ.get("EARSHOT_LOG", "turns")) / f"{turn_id}.json").write_text(json.dumps(turn, indent=1))
    log("turn", turn_id, [m.get("text") for m in turn.get("messages") or []])

    def typing():
        try:
            http.post(f"{base}/typing", headers=auth, json={})
        except httpx.HTTPError:
            pass

    texts = [(m.get("text") or "").strip() for m in turn.get("messages") or []]
    try:
        typing()
        if texts and all(JOIN_CODE.fullmatch(t) for t in texts if t):
            reply = HELLO  # the shared-line join code is not a question
        else:
            reply = run_agent(client, to_claude(turn), on_step=typing)
        log("reply", reply.replace("\n", " | ")[:300])
        s = http.post(f"{base}/messages", headers=auth,
                      json={"text": reply, "idempotencyKey": f"{turn_id}-reply"})
        log("sent", s.status_code, s.text[:200])
        if s.status_code >= 400:
            raise RuntimeError(f"message_delivery_failed: {s.status_code} {s.text[:200]}")
        http.post(f"{base}/complete", headers=auth, json={"status": "completed"})
    except Exception as e:  # complete every turn we claim, even on failure
        log("turn failed", repr(e)[:300])
        http.post(f"{base}/complete", headers=auth, json={"status": "failed", "error": str(e)[:500]})


def main() -> None:
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--ask", help="ask one question in the terminal instead of serving Keiki")
    a = ap.parse_args()
    if a.ask:
        print(run_agent(anthropic.Anthropic(), [{"role": "user", "content": a.ask}]))
    else:
        serve()


if __name__ == "__main__":
    main()
