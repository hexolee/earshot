# Earshot

**Kill Brand24.** Earshot is a social listening agent you text on iMessage. Name a brand, product or person and it tells you what Reddit, YouTube and TikTok are saying about it right now: the mood, the threads people are piling into, the numbers behind them, and the two links worth opening.

Brand24's cheapest plan is $249 a month (Individual, billed monthly, checked Dec 18, 2026) for three keywords and a dashboard most people open once a week. Earshot is a text thread.

Built for the *We Kill Hackathon* with [Keiki](https://onkeiki.com) (the iMessage line) and [Monid](https://monid.ai) (the data).

## What the subscription charges for vs. what you text

| You pay Brand24 for | Text Earshot |
|---|---|
| Mention feed across platforms | "what are people saying about notion this week?" |
| Sentiment analysis | the first line of every answer is the mood, backed by upvotes, views and comment counts |
| "Why" behind a spike | "why are people annoyed?" (it opens the top thread and reads the comments) |
| Competitor comparison | "how does obsidian compare?" |

Every data call goes to a **free** Monid endpoint, so a question costs $0 in data. You pay only for the model.

## How it works

```
iMessage ──▶ Keiki shared line ──▶ inbox long-poll ──▶ earshot.py (one file)
                                                        │ model picks tools, runs them in parallel
                                                        ├─ search_reddit     Monid sft /free/reddit/search
                                                        ├─ reddit_comments   Monid sft /free/reddit/comments
                                                        ├─ search_youtube    Monid sft /free/youtube/search
                                                        ├─ youtube_comments  Monid sft /free/youtube/comments
                                                        ├─ search_tiktok     Monid sft /free/tiktok/search
                                                        └─ tiktok_comments   Monid sft /free/tiktok/comments
            ◀── one plain-text reply ── POST {turnUrl}/messages ◀──┘
```

- Keiki runs in **inbox mode** (Bring your own agent → Pull). The worker long-polls `GET /api/v1/harness/inbox/next`, so there is no public URL, tunnel or webhook to secure. Messages wait in Keiki while the worker is down.
- Each turn shows a typing bubble while the lookups run, sends one reply, and is always completed (`/complete`), even when a lookup fails.
- Tool results are trimmed to the fields a summary needs before the model sees them, and the prompt forbids numbers or quotes that are not in the results.
- The shared-line join code gets a one-line hello instead of a search.

## Run it

Needs [uv](https://docs.astral.sh/uv/). Dependencies are declared inside `earshot.py`.

```sh
cp .env.example .env     # MONID_API_KEY, KEIKI_API_KEY, ANTHROPIC_API_KEY
uv run earshot.py --ask "what are people saying about cursor this week?"   # terminal, no phone
uv run earshot.py        # serve the Keiki inbox
```

Keiki setup:

1. Sign up at onkeiki.com and create an agent.
2. Agent → Developers → Runtime → **Bring your own agent**, then **Create key** under the inbox instructions. Put it in `.env` as `KEIKI_API_KEY`.
3. Text the join code shown on the agent page (e.g. `K-XXXXXX`) to the shared number from iMessage, then ask anything.

Monid: create a key at [app.monid.ai](https://app.monid.ai). The social endpoints used here are free.

Model: any Anthropic Messages API compatible endpoint. Default `claude-sonnet-5-5`; set `EARSHOT_MODEL` and `ANTHROPIC_BASE_URL` to point it somewhere else.

## Limits

- Monid's free social tools are rate limited per workspace (about 50 calls an hour, 200 a day). One question uses 3 to 6 calls.
- Keiki's free shared line allows 5 inbound and 5 outbound messages per agent. A plan lifts that.
- Only public posts are read. Earshot says when a platform has nothing instead of filling the gap.

## License

MIT
