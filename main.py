"""
main.py
CLI entry point: fetch news for a list of stock tickers and summarize with Claude.

Usage examples:
    python main.py --tickers AAPL MSFT TSLA
    python main.py --input-file tickers.txt
    python main.py --input-file tickers.csv --tickers NVDA   # file + extra tickers combined
    python main.py --tickers AAPL --max-articles 5 --format markdown --output report.md
    python main.py --tickers AAPL NVDA --format json --output report.json

Ticker input file format (--input-file):
    Plain .txt: one ticker per line. Blank lines and lines starting with "#" are ignored.
        AAPL
        MSFT
        # this is a comment, ignored
        TSLA

    .csv: reads the first column of each row as a ticker. If the first row's first
    cell isn't a plausible ticker (e.g. a header like "ticker" or "symbol"), it's
    skipped automatically.
        ticker,notes
        AAPL,core holding
        MSFT,watchlist

Requires ANTHROPIC_API_KEY to be set in the environment (or in a .env file -
see .env.example).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import List

from dotenv import load_dotenv

from news_scraper import get_news_for_tickers
from summarizer import NewsSummarizer, DEFAULT_MODEL

# A plausible stock ticker: letters/digits, dots, or hyphens (e.g. AAPL, BRK.B, RDS-A)
TICKER_PATTERN = re.compile(r"^[A-Za-z0-9.\-]{1,10}$")


def read_tickers_from_file(path: str) -> List[str]:
    """Read stock tickers from a .txt (one per line) or .csv (first column) file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Ticker input file not found: {path}")

    tickers: List[str] = []

    if file_path.suffix.lower() == ".csv":
        with file_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            rows = [row for row in reader if row and row[0].strip()]

        if rows:
            first_cell = rows[0][0].strip()
            # Skip an apparent header row (e.g. "ticker", "symbol") rather than
            # treating the header label itself as a ticker.
            if not TICKER_PATTERN.match(first_cell) or first_cell.lower() in {
                "ticker",
                "tickers",
                "symbol",
                "symbols",
                "code",
                "codes",
                "stock",
            }:
                rows = rows[1:]

        tickers = [row[0].strip() for row in rows if row[0].strip()]

    else:  # treat anything else (.txt, no extension, etc.) as plain text
        with file_path.open("r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                tickers.append(line)

    return tickers


def parse_args():
    parser = argparse.ArgumentParser(description="Scrape and summarize stock news with Claude.")
    parser.add_argument(
        "--tickers", "-t", nargs="+", default=[], help="Stock ticker symbols, e.g. AAPL MSFT"
    )
    parser.add_argument(
        "--input-file",
        "-i",
        help="Path to a .txt (one ticker per line) or .csv (first column) file of tickers",
    )
    parser.add_argument(
        "--max-articles", "-n", type=int, default=8, help="Max articles per ticker to consider"
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        default=["yfinance", "google_news"],
        choices=["yfinance", "google_news"],
        help="Which news sources to use",
    )
    parser.add_argument(
        "--format", "-f", choices=["console", "markdown", "json"], default="console"
    )
    parser.add_argument("--output", "-o", help="File path to write the report to")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Claude model to use")
    return parser.parse_args()


def render_console(summaries: dict) -> str:
    lines = []
    for ticker, s in summaries.items():
        lines.append(f"\n{'=' * 60}\n{ticker}\n{'=' * 60}")
        lines.append(f"Sentiment: {s.get('sentiment', 'unknown').upper()}")
        lines.append(f"Reason: {s.get('sentiment_reason', '')}")
        lines.append(f"\nSummary:\n{s.get('summary', '')}")
        if s.get("key_points"):
            lines.append("\nKey points:")
            for point in s["key_points"]:
                lines.append(f"  - {point}")
        lines.append(f"\n(Based on {s.get('source_article_count', 0)} articles)")
    return "\n".join(lines)


def render_markdown(summaries: dict) -> str:
    lines = ["# Stock News Summary\n"]
    for ticker, s in summaries.items():
        lines.append(f"## {ticker}")
        lines.append(
            f"**Sentiment:** {s.get('sentiment', 'unknown').upper()} "
            f"— {s.get('sentiment_reason', '')}\n"
        )
        lines.append(s.get("summary", ""))
        if s.get("key_points"):
            lines.append("\n**Key points:**")
            for point in s["key_points"]:
                lines.append(f"- {point}")
        lines.append(f"\n*Based on {s.get('source_article_count', 0)} articles*\n")
    return "\n".join(lines)


def main():
    load_dotenv()
    args = parse_args()

    tickers: List[str] = []

    if args.input_file:
        try:
            tickers.extend(read_tickers_from_file(args.input_file))
        except FileNotFoundError as e:
            print(f"Error: {e}")
            sys.exit(1)

    tickers.extend(args.tickers)

    # Normalize (uppercase) and de-duplicate while preserving order
    seen = set()
    deduped_tickers = []
    for t in (t.upper() for t in tickers):
        if t not in seen:
            seen.add(t)
            deduped_tickers.append(t)
    tickers = deduped_tickers

    if not tickers:
        print("Error: no tickers provided. Use --tickers, --input-file, or both.")
        sys.exit(1)

    print(f"Fetching news for: {', '.join(tickers)} ...")
    news_by_ticker = get_news_for_tickers(
        tickers, max_articles=args.max_articles, sources=args.sources
    )

    for ticker, articles in news_by_ticker.items():
        print(f"  {ticker}: {len(articles)} articles found")

    print("Summarizing with Claude...")
    try:
        summarizer = NewsSummarizer(model=args.model)
    except (ImportError, ValueError) as e:
        print(f"Error: {e}")
        sys.exit(1)

    summaries = summarizer.summarize_many(news_by_ticker)

    if args.format == "json":
        output = json.dumps(summaries, indent=2)
    elif args.format == "markdown":
        output = render_markdown(summaries)
    else:
        output = render_console(summaries)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"\nReport written to {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()
