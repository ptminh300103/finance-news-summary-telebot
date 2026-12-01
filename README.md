# AI-Powered Cross-Asset Market Intelligence Bot

A Python-based Telegram bot that automates financial news discovery, market-impact ranking, and AI-powered cross-asset analysis.

The project aims to transform daily financial headlines into concise, actionable market intelligence by explaining **what happened, how markets reacted, and what might happen next**.

## 1. Project Objective

The primary goal is to develop an automated macroeconomic research assistant that delivers a daily briefing of the most significant global market-moving developments.

Unlike conventional news summarizers, the bot should go beyond reporting headlines to analyze the economic transmission mechanisms connecting news to financial markets.

For every major development, the bot should answer:

1. **What happened?** — A concise factual summary.
2. **Why does it matter?** — How the development changes economic or market expectations.
3. **How did markets react?** — Observed movements supported by credible reporting or market data.
4. **What might happen next?** — Conditional implications for relevant asset classes.

The intended output resembles a short institutional macro research briefing rather than a general news digest.

## 2. Core Features

### Automated Global Morning Briefing

- Automatically generates a briefing at **8:00 AM Singapore time**.
- Retrieves recent macroeconomic and financial news.
- Groups articles covering the same underlying event.
- Ranks developments by market significance.
- Selects approximately 5–10 important stories, depending on available news.
- Conducts additional web research on selected developments.
- Generates concise cross-asset analysis.
- Sends the briefing through Telegram.

The bot should not fill the briefing with irrelevant stories merely to reach a fixed article count.

### Regional Market Briefings

Supports on-demand regional analysis through Telegram commands.

| Command | Coverage |
|---|---|
| `/morning` | Global market briefing; also useful for manual testing |
| `/singapore` | Singapore economy, MAS, SGD, STI and local sectors |
| `/china` | PBOC, CNY, Chinese equities, property and economic activity |
| `/japan` | BOJ, JPY, JGB yields, Japanese equities and exporters |
| `/taiwan` | TWD, Taiwan equities, semiconductors and technology supply chains |
| `/us` | Federal Reserve, US Treasury yields, USD and US equities |
| `/europe` | ECB, EUR, European government bonds and equities |

Regional commands accept an optional lookback period.

Examples:

- `/japan` — Japan-focused news from the preceding 24 hours.
- `/china 7` — China-focused developments from the preceding seven days.
- `/us 3` — US market developments from the preceding three days.

Regional analysis should include important global spillovers rather than only domestic news.

## 3. System Architecture

The intended processing pipeline is:

```text
Daily scheduler / Telegram command
                |
                v
   Google News RSS retrieval
      GDELT supplement
   Official institution RSS
                |
                v
      Article normalization
      and deduplication
                |
                v
       AI event grouping
                |
                v
    Market significance ranking
                |
                v
   Targeted OpenAI web research
                |
                v
     Cross-asset interpretation
                |
                v
      Telegram formatting
                |
                v
        Briefing delivery
```

### Module Responsibilities

| Module | Responsibility |
|---|---|
| `main.py` | Telegram commands, bot initialization and scheduling |
| `config.py` | Environment configuration, regions and model settings |
| `news_fetcher.py` | Google News RSS, GDELT and official RSS discovery, filtering and normalization |
| `event_grouper.py` | Group related articles into distinct underlying events |
| `news_ranker.py` | Evaluate and rank events by market significance |
| `market_analyzer.py` | Additional web research, observed reactions and forward-looking implications |
| `briefing_formatter.py` | Convert structured analysis into concise Telegram messages |
| `briefing_service.py` | Orchestrate the complete research and delivery pipeline |

This describes the intended architecture from the latest development discussions. Codex should inspect the actual repository and reconcile any differences before modifying code.

## 4. News Retrieval Strategy

The current discovery architecture uses **Google News RSS as the primary source**, **GDELT as a supplementary global source**, and verified official institutional RSS feeds for primary announcements. OpenAI web search remains the deeper research stage.

### Free News Discovery Sources

Google News RSS is the primary discovery source for global macroeconomic and cross-asset developments. The global briefing searches North American, European, East Asian and Southeast Asian editions, including localized Japanese, Chinese, Taiwanese, Korean, German and French queries. This broadens discovery beyond US English while preserving the existing localized retrieval used by regional commands. Candidate articles retain the edition and discovery-region metadata, and duplicates found across editions are merged before event grouping. The candidate cap interleaves regional discoveries to reduce the chance that a high-volume edition crowds out less-covered regions; it does not impose geographic quotas on the final briefing stories. All events are ranked together using global market significance, and article volume is not treated as market impact.

RSS publication dates are parsed as timezone-aware UTC timestamps and checked against the requested lookback window. Google redirect links are resolved for a small bounded batch when possible; otherwise the original valid RSS link is retained. Retrieval logs report candidate counts by discovery region and provider, before and after the candidate cap.

GDELT supplements coverage with recent global and regional searches. Requests are serialized with at least five seconds between calls, including retries, to respect its public rate limit. GDELT's article-list response provides a `seendate` (when GDELT observed the article), not a guaranteed publisher publication time. These records are marked `timestamp_type=indexed_at` and still must fall within the requested window. Check the publisher page before treating a GDELT timestamp as the original publication time.

Official RSS feeds currently cover the Federal Reserve, European Central Bank, Bank of Japan and Bank of England. Official items receive a higher minimum factual-reliability score during event ranking; that does not automatically make them market-moving. Other institutions are added only after their feeds are verified.

Provider failures are isolated: an unavailable RSS feed or GDELT search does not discard articles from successful providers. The default morning window remains the preceding 24 hours; regional commands accept a 1–30 day lookback. Articles without a valid timestamp or outside the requested window are excluded. RSS and GDELT improve discovery but do not guarantee comprehensive coverage.

### OpenAI Web Research

After selecting important developments, OpenAI web search investigates the original news and retrieves additional supporting information.

The research stage should prioritize:

- Official announcements and primary sources.
- Reliable financial reporting.
- Consensus expectations when available.
- Documented market reactions.
- Relevant economic transmission mechanisms.

The model must not invent market prices, publication dates, consensus forecasts or source references.

## 5. Event Grouping and Ranking

### Event Deduplication

Multiple articles describing the same underlying development should be grouped into one event.

For example, several articles about the same Federal Reserve announcement should not occupy multiple briefing slots.

However, separate events affecting the same market must remain distinct.

A Federal Reserve speech and an inflation release are different events, even if both influence interest-rate expectations.

### Market Significance Ranking

The proposed ranking system uses five criteria:

| Criterion | Weight |
|---|---:|
| Potential market impact | 35% |
| Breadth across markets | 20% |
| Surprise or new information | 20% |
| Timeliness | 15% |
| Evidence reliability | 10% |

These are heuristic editorial weights, not empirically calibrated measures of market impact.

The ranking process should generally prioritize developments that affect multiple markets or materially change growth, inflation, monetary policy or risk expectations.

A major central-bank decision should usually receive more attention than a routine corporate announcement, although exceptionally important corporate developments may still qualify.

**Critical principle:** Markets react to surprises and changes in expectations, not simply whether an economic announcement appears positive or negative.

When consensus data is unavailable, the model must not invent an economic surprise.

## 6. Cross-Asset Analysis

This is the central analytical component of the project.

For each selected event, the model should reason through:

```text
New information
      |
      v
Change in expectations
      |
      v
Economic transmission mechanism
      |
      v
Cross-asset implications
```

Relevant asset classes include:

- **Rates:** Central-bank expectations, sovereign bond yields and yield curves.
- **FX:** Interest-rate differentials, capital flows and risk sentiment.
- **Equities:** Earnings expectations, discount rates, sector exposure and valuations.
- **Commodities:** Supply and demand, real yields, inflation expectations and geopolitical risk.
- **Credit:** Credit spreads, funding conditions and default risk.

The model should only include asset classes with meaningful connections to the development.

### Observed Market Reactions vs. Forward-Looking Implications


## 5. Current Technology Stack

- Python 3
- `python-telegram-bot`
- OpenAI API
- Google News RSS
- GDELT DOC API
- Official institutional RSS feeds
- `requests`
- `python-dotenv`
- APScheduler through the Telegram job queue

The application uses environment variables for API credentials.

Expected configuration:

```env
OPENAI_API_KEY=your_openai_api_key
TELEGRAM_TOKEN=your_telegram_token
TELEGRAM_CHAT_ID=your_chat_id

OPENAI_MODEL=gpt-4o-mini
OPENAI_SEARCH_MODEL=gpt-4.1-mini
```

Actual model and web-search availability should be verified against the configured OpenAI API account.

