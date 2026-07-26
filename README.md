# SSumarizer
# Stock News Summarizer

Give it a list of stock tickers, and it will:
1. Scrape recent news for each ticker from **Yahoo Finance** (`yfinance`) and **Google News RSS**
2. Send the collected headlines/snippets to **Claude** (Anthropic API)
3. Return a structured summary per stock: plain-English summary, key points, and sentiment

## Project layout

```
stock_news_summarizer/
├── main.py            # CLI entry point
├── news_scraper.py     # fetches news from Yahoo Finance + Google News RSS
├── summarizer.py        # sends articles to Claude and parses the response
├── requirements.txt
└── .env.example
```

## Setup

```bash
cd stock_news_summarizer
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# then edit .env and paste in your Anthropic API key
```

Get an API key at https://console.anthropic.com/ (Settings → API Keys).

## Usage

Basic run, printed to console:
```bash
python main.py --tickers AAPL MSFT TSLA
```

### Reading tickers from a file

Instead of (or in addition to) `--tickers`, you can point at a file with `--input-file` / `-i`:

```bash
python main.py --input-file tickers.txt
python main.py --input-file tickers.csv
python main.py --input-file tickers.txt --tickers NVDA   # file + extra tickers, merged & de-duped
```

Two example input files are included:

- **`tickers.txt`** — one ticker per line; blank lines and lines starting with `#` are ignored:
  ```
  AAPL
  MSFT
  TSLA
  NVDA
  ```
- **`tickers.csv`** — reads the first column of each row; an obvious header row (e.g. `ticker`, `symbol`) is detected and skipped automatically:
  ```
  ticker,notes
  AAPL,core holding
  MSFT,watchlist
  ```

Tickers from the file and from `--tickers` are combined and de-duplicated, so you can keep a standing watchlist file and still add one-off tickers on the command line.

Save a Markdown report:
```bash
python main.py --tickers AAPL NVDA --format markdown --output report.md
```

Save a JSON report (useful if you want to feed it into another tool/dashboard):
```bash
python main.py --tickers AAPL NVDA --format json --output report.json
```

Other options:
```bash
python main.py --tickers AAPL \
    --max-articles 10 \                  # how many articles per ticker to pull in
    --sources yfinance google_news \     # restrict to one source if you want
    --model claude-sonnet-4-5            # which Claude model to use
```

## How it works

- **`news_scraper.py`** pulls headlines two ways:
  - `yfinance`'s built-in `.news` property, which surfaces Yahoo Finance's own news feed for a ticker
  - Google News' public RSS search feed for `"<TICKER> stock"`, which catches wider coverage
  - Results are merged and de-duplicated by title before being capped at `max_articles`
- **`summarizer.py`** builds a prompt from the collected headlines/snippets and calls the Claude API, asking it to return strict JSON (summary, key points, sentiment) so the output is easy to render or pipe elsewhere
- **`main.py`** wires it together as a CLI and can render output as console text, Markdown, or JSON

## Notes & things you may want to extend

- **Only headlines/snippets are sent to Claude**, not full article bodies — this keeps costs low and avoids paywall/scraping issues. If you want deeper analysis, add a step that fetches and extracts full article text (e.g. with `trafilatura` or `newspaper3k`) before summarizing — just watch out for paywalls and be respectful of each site's `robots.txt` and terms of use.
- **Rate limits**: Google News RSS and Yahoo Finance are free and unauthenticated, so avoid hammering them with very large ticker lists — there's a small delay built in between tickers (`delay_seconds` in `get_news_for_tickers`).
- **Model name**: `claude-sonnet-4-5` is set as the default in `summarizer.py` — swap in whichever model string your API key currently has access to if needed.
- **Scheduling**: to run this daily/on a schedule, wrap `main()` in a cron job or task scheduler, or adapt it into a small script that emails/Slacks the Markdown output.
- **Legal/ethical note**: Google News RSS and Yahoo Finance's news endpoint are used here as they're intended for this kind of lightweight, non-bulk querying. If you later add scraping of full article pages, check each site's terms of service and `robots.txt` first.
