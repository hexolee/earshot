<h1 align="center">Earshot</h1>

<p align="center"><strong>Social listening you text.</strong></p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.11+"></a>
  <a href="https://docs.astral.sh/uv/"><img src="https://img.shields.io/badge/uv-261230?logo=uv&amp;logoColor=DE5FE9" alt="uv"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-238636" alt="MIT license"></a>
  <a href="https://onkeiki.com"><img src="https://img.shields.io/badge/iMessage-Keiki-0879F9" alt="iMessage via Keiki"></a>
  <a href="https://monid.ai"><img src="https://img.shields.io/badge/Data-Monid-5355C7" alt="Data from Monid"></a>
  <img src="https://img.shields.io/badge/We%20Kill-Hackathon-ED543B" alt="We Kill Hackathon">
</p>

<p align="center">
  <a href="https://x.com/Hexo_Axie/status/2133859749188022743"><strong>Watch demo</strong></a> &nbsp; / &nbsp;
  <a href="#the-imessage-thread">Read thread</a> &nbsp; / &nbsp;
  <a href="#run-locally">Setup</a>
</p>

![A hand holds a phone as someone texts Earshot, “what are people saying about notion this week?”](docs/img/shot-7.25.jpg)

<p align="center">
  <img src="docs/img/shot-21.0.jpg" width="32%" alt="Earshot finds a Reddit discussion about Notion’s block limit.">
  <img src="docs/img/shot-29.5.jpg" width="32%" alt="A follow-up narrows the complaints to limits and trust.">
  <img src="docs/img/shot-40.87.jpg" width="32%" alt="A comparison turns up a popular thread about Obsidian plugins.">
</p>

Text Earshot the name of a brand, product or person. It searches public posts on **Reddit, YouTube and TikTok** and sends one iMessage back. The first line tells you how people feel. The rest points to specific posts, with upvotes, views or comment counts and up to two links worth opening.

Brand24’s cheapest plan, Individual, covered three keywords for **$249/month** (monthly billing, checked December 18, 2026). Earshot uses Monid’s free endpoints, so data costs **$0 per question**. You pay for the model and can use Keiki’s free line within its [message limits](#limits).

## The iMessage thread

In this exchange from the demo recording, neither follow-up mentions Notion. Keiki sends the conversation history with each message, so Earshot knows which product to compare with Obsidian.

<p align="right"><img src="docs/img/msg_q1.png" width="451" alt="What are people saying about Notion this week?"></p>
<p><img src="docs/img/msg_dots.png" width="84" alt="Earshot is typing."></p>
<p><img src="docs/img/msg_r1.png" width="462" alt="Mixed. Fans share workflows, but a Reddit post about the 5,000-block limit got 32 upvotes and 12 comments. Another thread discussed alternatives."></p>

<p align="right"><img src="docs/img/msg_q2.png" width="260" alt="Why are people annoyed?"></p>
<p><img src="docs/img/msg_r2.png" width="479" alt="Limits and trust. Alongside the block limit discussion, a thread about backup reliability drew 37 comments."></p>

<p align="right"><img src="docs/img/msg_q3.png" width="294" alt="How does Obsidian compare?"></p>
<p><img src="docs/img/msg_r3.png" width="479" alt="Obsidian drew more engagement on Reddit. A plugin discussion got 328 upvotes and 167 comments. Another user spent more time managing their vault than doing research."></p>

## How it works

```mermaid
flowchart TD
    I[iMessage] --> K["Keiki shared line (Pull)"]
    K --> E["earshot.py (LLM tool loop)"]
    E --> M["Monid free social API"]
    M --> R[Reddit]
    M --> Y[YouTube]
    M --> T[TikTok]
```

1. **Receive the question.** The worker long-polls Keiki’s inbox at `GET /api/v1/harness/inbox/next`. Messages wait there while the worker is offline. You don’t need a public URL, tunnel or webhook.
2. **Look up the evidence.** The model chooses tools and the worker runs them in parallel. For a comparison, it searches both topics and compares volume, engagement and mood. For a “why” question, it reads comments on a top post or video.
3. **Text back.** Keiki shows a typing bubble during lookups. The worker trims the results, and the prompt tells the model to use only numbers and quotes it found. The worker sends one plain-text reply via `POST {turnUrl}/messages` and calls `/complete` even if a lookup fails.

<details>
<summary>Monid tools and endpoints</summary>

All six tools use Monid’s `sft` provider.

| Tool | Endpoint |
| --- | --- |
| `search_reddit` | `/free/reddit/search` |
| `reddit_comments` | `/free/reddit/comments` |
| `search_youtube` | `/free/youtube/search` |
| `youtube_comments` | `/free/youtube/comments` |
| `search_tiktok` | `/free/tiktok/search` |
| `tiktok_comments` | `/free/tiktok/comments` |

</details>

## Run locally

Install [uv](https://docs.astral.sh/uv/). [`earshot.py`](earshot.py) declares its Python version and dependencies inline.

### Try it in the terminal

From the repository root, copy the example configuration.

```sh
cp .env.example .env
```

Add two keys to `.env`.

- Set `MONID_API_KEY` to a key from [Monid](https://app.monid.ai).
- Set `ANTHROPIC_API_KEY` to your model provider’s API key.

Ask a question without a phone or Keiki account.

```sh
uv run earshot.py --ask "what are people saying about cursor this week?"
```

The default model is `claude-sonnet-5-5`. To use another model or an Anthropic Messages API-compatible endpoint, set `EARSHOT_MODEL` or `ANTHROPIC_BASE_URL` in `.env`.

### Connect iMessage

1. Create an agent at [Keiki](https://onkeiki.com).
2. Open **Agent → Developers → Runtime → Bring your own agent** and choose **Pull**. Under the inbox instructions, select **Create key** and save it as `KEIKI_API_KEY` in `.env`.
3. Start the worker and leave it running.

   ```sh
   uv run earshot.py
   ```

4. In iMessage, send the join code from the agent page to the shared number. Earshot replies with a short hello. Send your question in the same thread.

## Limits

- **Monid** allows about 50 free social API calls per hour and 200 per day per workspace. A question typically uses 3 to 6 calls.
- **Keiki** allows 5 inbound and 5 outbound messages per agent on the free shared line.
- **Coverage** is limited to public posts and comments. If a platform returns nothing, Earshot says so.

## License

[MIT](LICENSE)
