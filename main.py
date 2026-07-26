"""
main.py
CLI entry point: fetch news for a list of stock tickers and summarize with Claude.

Usage examples:
    python main.py --tickers AAPL MSFT TSLA
    python main.py --tickers AAPL --max-articles 5 --format markdown --output report.md
    python main.py --tickers AAPL NVDA --format json --output report.json

Requires ANTHROPIC_API_KEY to be set in the environment (or in a .env file -
see .env.example).
"""

from __future__ import annotations

import argparse
import json
import sys

from dotenv import load_dotenv

from news_scraper import get_news_for_tickers
from summarizer import NewsSummarizer, DEFAULT_MODEL


def parse_args():
    parser = argparse.ArgumentParser(description="Scrape and summarize stock news with Claude.")
    parser.add_argument(
        "--tickers", "-t", nargs="+", required=True, help="Stock ticker symbols, e.g. AAPL MSFT"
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

    tickers = [t.upper() for t in args.tickers]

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
