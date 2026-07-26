"""
news_scraper.py
Fetches recent news articles for given stock tickers using:
  1. Yahoo Finance (via yfinance) - structured, ticker-aware news
  2. Google News RSS - broader web coverage, no API key required

Each article is returned as a dict:
  {
      "title": str,
      "publisher": str,
      "link": str,
      "published": str,   # date string
      "snippet": str,     # short summary/snippet if available
      "source": str,      # "yfinance" or "google_news"
  }
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import List, Dict, Optional
from urllib.parse import quote_plus

import requests
import feedparser

try:
    import yfinance as yf
except ImportError:
    yf = None

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

REQUEST_TIMEOUT = 10


def fetch_yfinance_news(ticker: str, max_articles: int = 8) -> List[Dict]:
    """Fetch news for a ticker directly from Yahoo Finance via yfinance."""
    if yf is None:
        return []

    try:
        t = yf.Ticker(ticker)
        raw_news = t.news or []
    except Exception as e:
        print(f"[yfinance] Could not fetch news for {ticker}: {e}")
        return []

    articles = []
    for item in raw_news[:max_articles]:
        # Newer yfinance versions nest the payload under "content"; older
        # versions use a flat structure. Handle both defensively.
        content = item.get("content", item) if isinstance(item, dict) else {}

        title = content.get("title") or item.get("title")

        click_through = content.get("clickThroughUrl")
        link = click_through.get("url") if isinstance(click_through, dict) else item.get("link")

        provider = content.get("provider")
        publisher = provider.get("displayName") if isinstance(provider, dict) else item.get("publisher")

        pub_date = content.get("pubDate") or item.get("providerPublishTime")
        if isinstance(pub_date, (int, float)):
            pub_date = datetime.fromtimestamp(pub_date, tz=timezone.utc).isoformat()

        if not title or not link:
            continue

        articles.append(
            {
                "title": title,
                "publisher": publisher or "Unknown",
                "link": link,
                "published": pub_date or "",
                "snippet": content.get("summary", "") or "",
                "source": "yfinance",
            }
        )

    return articles


def fetch_google_news_rss(
    ticker: str, company_name: Optional[str] = None, max_articles: int = 8
) -> List[Dict]:
    """Fetch news via the Google News RSS search feed. No API key required."""
    query_terms = f"{ticker} stock"
    if company_name:
        query_terms = f"{company_name} ({ticker}) stock"

    url = (
        "https://news.google.com/rss/search?q="
        f"{quote_plus(query_terms)}&hl=en-US&gl=US&ceid=US:en"
    )

    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[google_news] Could not fetch RSS for {ticker}: {e}")
        return []

    feed = feedparser.parse(resp.content)

    articles = []
    for entry in feed.entries[:max_articles]:
        source_field = entry.get("source")
        publisher = source_field.get("title") if isinstance(source_field, dict) else "Google News"

        articles.append(
            {
                "title": entry.get("title", ""),
                "publisher": publisher,
                "link": entry.get("link", ""),
                "published": entry.get("published", ""),
                "snippet": entry.get("summary", ""),
                "source": "google_news",
            }
        )

    return articles


def get_news_for_ticker(
    ticker: str,
    company_name: Optional[str] = None,
    max_articles: int = 8,
    sources: Optional[List[str]] = None,
) -> List[Dict]:
    """
    Combine news from all enabled sources for a single ticker, de-duplicated by title.
    sources: subset of ["yfinance", "google_news"]. Defaults to both.
    """
    sources = sources or ["yfinance", "google_news"]
    combined: List[Dict] = []

    if "yfinance" in sources:
        combined.extend(fetch_yfinance_news(ticker, max_articles=max_articles))

    if "google_news" in sources:
        combined.extend(
            fetch_google_news_rss(ticker, company_name=company_name, max_articles=max_articles)
        )

    # De-duplicate by normalized title, preserving order
    seen_titles = set()
    deduped = []
    for article in combined:
        norm_title = article["title"].strip().lower()
        if norm_title and norm_title not in seen_titles:
            seen_titles.add(norm_title)
            deduped.append(article)

    return deduped[:max_articles]


def get_news_for_tickers(
    tickers: List[str],
    max_articles: int = 8,
    sources: Optional[List[str]] = None,
    delay_seconds: float = 0.5,
) -> Dict[str, List[Dict]]:
    """Fetch news for multiple tickers. Returns {ticker: [articles]}."""
    results = {}
    for ticker in tickers:
        results[ticker] = get_news_for_ticker(ticker, max_articles=max_articles, sources=sources)
        time.sleep(delay_seconds)  # be polite to the endpoints
    return results
