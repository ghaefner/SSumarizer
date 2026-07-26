"""
summarizer.py
Uses the Anthropic Claude API to summarize scraped news articles for a stock.
"""

from __future__ import annotations

import os
import json
from typing import List, Dict, Optional

try:
    import anthropic
except ImportError:
    anthropic = None

# Update this to whichever current Claude model your API key has access to.
DEFAULT_MODEL = "claude-sonnet-4-5"

SYSTEM_PROMPT = """You are a financial news analyst. You will be given a stock ticker \
and a list of recent news article titles/snippets about that stock. Summarize what is \
happening with the stock based ONLY on the provided articles. Do not invent information \
that isn't supported by the articles.

Respond ONLY with valid JSON in this exact shape, no markdown fences, no preamble:
{
  "ticker": "<ticker>",
  "summary": "<3-5 sentence plain-English summary of the key news>",
  "key_points": ["<point 1>", "<point 2>", "..."],
  "sentiment": "positive" | "negative" | "neutral" | "mixed",
  "sentiment_reason": "<one sentence explaining the sentiment call>"
}
"""


class NewsSummarizer:
    def __init__(self, api_key: Optional[str] = None, model: str = DEFAULT_MODEL):
        if anthropic is None:
            raise ImportError(
                "The 'anthropic' package is required. Install it with: pip install anthropic"
            )
        api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError(
                "No Anthropic API key found. Set the ANTHROPIC_API_KEY environment "
                "variable (see .env.example) or pass api_key= explicitly."
            )
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def _build_user_prompt(self, ticker: str, articles: List[Dict]) -> str:
        if not articles:
            return (
                f"Ticker: {ticker}\n\nNo recent articles were found for this ticker. "
                'Respond with the JSON shape described, noting that no news was found, '
                'sentiment "neutral".'
            )

        lines = [f"Ticker: {ticker}", "", "Articles:"]
        for i, a in enumerate(articles, 1):
            lines.append(
                f"{i}. Title: {a.get('title', '')}\n"
                f"   Publisher: {a.get('publisher', '')}\n"
                f"   Published: {a.get('published', '')}\n"
                f"   Snippet: {a.get('snippet', '')[:400]}"
            )
        return "\n".join(lines)

    def summarize(self, ticker: str, articles: List[Dict]) -> Dict:
        """Send articles to Claude and return a parsed summary dict."""
        user_prompt = self._build_user_prompt(ticker, articles)

        response = self.client.messages.create(
            model=self.model,
            max_tokens=800,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )

        raw_text = "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        ).strip()

        # Strip accidental markdown fences just in case the model adds them
        cleaned = raw_text.replace("```json", "").replace("```", "").strip()

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            parsed = {
                "ticker": ticker,
                "summary": raw_text,
                "key_points": [],
                "sentiment": "unknown",
                "sentiment_reason": "Model response was not valid JSON; showing raw output.",
            }

        parsed["source_article_count"] = len(articles)
        return parsed

    def summarize_many(self, news_by_ticker: Dict[str, List[Dict]]) -> Dict[str, Dict]:
        return {
            ticker: self.summarize(ticker, articles)
            for ticker, articles in news_by_ticker.items()
        }
