"""
research.py — Real RSS scraper with AI-powered relevance filtering.

Flow:
  1. Parse RSS feeds from all 6 sources (with 30-day date filter)
  2. Deduplicate by URL
  3. Send all articles to Groq in a single batch call
  4. Parse Groq's scores — keep only articles scoring >= 7/10
  5. Return top 5 by score (sorted best first)
"""

import os
import json
import re
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List

import feedparser
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage

from agent.state import AgentState, Article

# ─────────────────────────────────────────────────────────────────────────────
# Source configuration
# ─────────────────────────────────────────────────────────────────────────────

RSS_SOURCES = [
    {
        "name": "Adgully",
        "feed_url": "https://www.adgully.com/feed",
        "fallback_url": "https://www.adgully.com/rss",
        "home_url": "https://www.adgully.com/",
    },
    {
        "name": "Social Samosa",
        "feed_url": "https://www.socialsamosa.com/feed/",
        "home_url": "https://www.socialsamosa.com/",
    },
    {
        "name": "Afaqs",
        "feed_url": "https://www.afaqs.com/rss.xml",
        "fallback_url": "https://www.afaqs.com/feed",
        "home_url": "https://www.afaqs.com/",
    },
    {
        "name": "Storyboard18",
        "feed_url": "https://www.storyboard18.com/feed",
        "fallback_url": "https://www.storyboard18.com/rss",
        "home_url": "https://www.storyboard18.com/",
    },
    {
        "name": "Brand Equity (ET)",
        "feed_url": "https://brandequity.economictimes.indiatimes.com/rss/topstories",
        "home_url": "https://brandequity.economictimes.indiatimes.com/",
    },
    {
        "name": "The Drum",
        "feed_url": "https://www.thedrum.com/feed",
        "home_url": "https://www.thedrum.com/",
    },
]

CUTOFF_DAYS = 30      # Only articles from the last 30 days
MAX_RESULTS = 6       # Expanded to 6 to fit one from each source
MIN_SCORE   = 6       # Groq must score >= 6/10 to be kept

# ─────────────────────────────────────────────────────────────────────────────
# Helper: fetch one RSS feed safely
# ─────────────────────────────────────────────────────────────────────────────

def _parse_feed(source: dict) -> List[dict]:
    """Parse a single RSS source and return raw entries."""
    entries = []
    urls_to_try = [source["feed_url"]]
    if "fallback_url" in source:
        urls_to_try.append(source["fallback_url"])

    # Many sites block the default feedparser/Python user agent
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    rss_success = False
    for url in urls_to_try:
        try:
            feed = feedparser.parse(url, request_headers=headers)
            if feed.entries:
                print(f"  [{source['name']}] Found {len(feed.entries)} entries via RSS from {url}")
                for entry in feed.entries:
                    entries.append({
                        "source": source["name"],
                        "title": entry.get("title", ""),
                        "url": entry.get("link", ""),
                        "summary": entry.get("summary", entry.get("description", "")),
                        "published": entry.get("published_parsed", None),
                    })
                rss_success = True
                break  # Got entries, don't try fallback
            else:
                pass
        except Exception as e:
            pass

    # Fallback to HTML scraping if RSS failed
    if not rss_success and "home_url" in source:
        print(f"  [{source['name']}] RSS failed. Falling back to scraping {source['home_url']}...")
        import requests
        from bs4 import BeautifulSoup
        try:
            html = requests.get(source['home_url'], headers=headers, timeout=10).text
            soup = BeautifulSoup(html, 'html.parser')
            seen_urls = set()
            count = 0
            for a in soup.find_all('a', href=True):
                href = a['href']
                if href.startswith('/'):
                    href = source['home_url'].rstrip('/') + href
                # Heuristic: long URL implies article
                if len(href.split('-')) > 3 and 'category' not in href and 'author' not in href:
                    if href not in seen_urls:
                        seen_urls.add(href)
                        title = a.text.strip()
                        if len(title) > 20: 
                            entries.append({
                                "source": source["name"],
                                "title": title,
                                "url": href,
                                "summary": title, # Use title as summary
                                "published": None,
                            })
                            count += 1
                if count >= 10: # Read up to 10 articles
                    break
            print(f"  [{source['name']}] Found {count} entries via HTML scraping.")
        except Exception as e:
            print(f"  [{source['name']}] Error scraping HTML: {e}")

    return entries


def _is_within_cutoff(published_parsed) -> bool:
    """Return True if the article was published within CUTOFF_DAYS."""
    if published_parsed is None:
        return True  # Unknown date → include and let AI decide
    try:
        pub_dt = datetime(*published_parsed[:6], tzinfo=timezone.utc)
        cutoff = datetime.now(timezone.utc) - timedelta(days=CUTOFF_DAYS)
        return pub_dt >= cutoff
    except Exception:
        return True


def _clean_html(text: str) -> str:
    """Strip HTML tags and trim whitespace from summary text."""
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:500]  # Cap at 500 chars to keep prompt size manageable

# ─────────────────────────────────────────────────────────────────────────────
# AI scoring via Groq
# ─────────────────────────────────────────────────────────────────────────────

def _score_articles_with_ai(raw_articles: List[dict]) -> List[dict]:
    """
    Send all articles to Groq in one shot.
    Returns the same list with a 'score' field added to each item.
    """
    if not raw_articles:
        return []

    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0)

    # Build a numbered list of articles for the prompt
    article_list = "\n\n".join(
        f"{i+1}. Title: {a['title']}\n   Source: {a['source']}\n   Summary: {_clean_html(a['summary'])}"
        for i, a in enumerate(raw_articles)
    )

    system = """You are a content curator for a senior marketing professional in India who wants to build thought leadership on LinkedIn.

Your job is to score each article on a scale of 1 to 10 based on these criteria:
- **Relevance** (most important): Is it about brand marketing, D2C branding, advertising, or marketing strategy? Especially relevant to Indian startups or the Indian market.
- **Engagement potential**: Would this spark discussion, debate, or strong opinions in the marketing community?
- **Thought leadership value**: Does it contain insights, data, or a fresh perspective — not just news?
- **Recency-feel**: Is it about a current trend, not something generic or evergreen?

SCORING GUIDE:
- 9-10: Must read. Highly relevant, insightful, Indian market angle, likely to get strong engagement.
- 7-8: Good. Relevant and engaging but may lack an Indian angle or strong opinion hook.
- 5-6: Average. Tangentially related or generic.
- 1-4: Not relevant. Irrelevant topic, clickbait, or too product/company-specific.

Return ONLY a valid JSON array, nothing else. Example:
[{"index": 1, "score": 8, "reason": "Strong D2C angle with India-specific data"},
 {"index": 2, "score": 4, "reason": "Too product-specific, not thought leadership material"}]"""

    human = f"Please score these {len(raw_articles)} articles:\n\n{article_list}"

    try:
        response = llm.invoke([SystemMessage(content=system), HumanMessage(content=human)])
        raw_json = response.content.strip()
        # Strip markdown code fences if present
        raw_json = re.sub(r"^```(?:json)?|```$", "", raw_json, flags=re.MULTILINE).strip()
        scores = json.loads(raw_json)

        score_map = {item["index"]: item for item in scores}
        for i, article in enumerate(raw_articles):
            score_item = score_map.get(i + 1, {})
            article["score"] = score_item.get("score", 0)
            article["ai_reason"] = score_item.get("reason", "")

    except Exception as e:
        print(f"  [AI Scorer] Error parsing scores: {e}. Assigning default score of 5.")
        for article in raw_articles:
            article["score"] = 5
            article["ai_reason"] = "Scoring unavailable"

    return raw_articles

# ─────────────────────────────────────────────────────────────────────────────
# Main node
# ─────────────────────────────────────────────────────────────────────────────

def research_node(state: AgentState) -> Dict[str, Any]:
    print("\nExecuting Research Node...")
    print(f"Fetching RSS feeds from {len(RSS_SOURCES)} sources (last {CUTOFF_DAYS} days)...\n")

    # 1. Fetch all feeds
    all_raw: List[dict] = []
    seen_urls = set()

    for source in RSS_SOURCES:
        entries = _parse_feed(source)
        for entry in entries:
            url = entry.get("url", "")
            if not url or url in seen_urls:
                continue
            if not _is_within_cutoff(entry.get("published")):
                continue
            seen_urls.add(url)
            all_raw.append(entry)

    print(f"\nTotal unique articles within {CUTOFF_DAYS} days: {len(all_raw)}")

    if not all_raw:
        print("No articles found from RSS feeds. Check feed URLs.")
        return {"scraped_articles": []}

    # 2. AI scoring
    print(f"Sending {len(all_raw)} articles to Groq for relevance scoring...")
    scored = _score_articles_with_ai(all_raw)

    # 3. Filter and sort
    filtered = [a for a in scored if a.get("score", 0) >= MIN_SCORE]
    filtered.sort(key=lambda x: x.get("score", 0), reverse=True)
    
    # Select at least one from each source
    top = []
    covered_sources = set()
    
    # First pass: take the best article from each source
    for a in filtered:
        if a["source"] not in covered_sources:
            top.append(a)
            covered_sources.add(a["source"])
            
    # Second pass: fill the remaining slots with the highest scoring overall
    for a in filtered:
        if len(top) >= MAX_RESULTS:
            break
        if a not in top:
            top.append(a)

    top.sort(key=lambda x: x.get("score", 0), reverse=True)

    print(f"\nAfter AI filtering (score >= {MIN_SCORE}): {len(filtered)} articles kept")
    print(f"Returning top {len(top)} articles:\n")
    for a in top:
        print(f"  [{a['score']}/10] {a['title']} ({a['source']})")
        print(f"         -> {a['ai_reason']}")

    # 4. Convert to Article TypedDict
    articles = [
        Article(
            title=a["title"],
            url=a["url"],
            summary=_clean_html(a.get("summary", "")),
            content=None,  # Full content fetch can be added later (e.g. via newspaper3k)
        )
        for a in top
    ]

    print(f"\nFound {len(articles)} articles to present.")
    return {"scraped_articles": articles}
