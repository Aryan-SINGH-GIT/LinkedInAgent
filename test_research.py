"""Quick test to verify RSS scraper + AI scoring works end-to-end."""
import sys
sys.path.insert(0, ".")

from dotenv import load_dotenv
load_dotenv()

from agent.nodes.research import research_node

result = research_node({})
articles = result.get("scraped_articles", [])

print(f"\n{'='*60}")
print(f"FINAL RESULT: {len(articles)} articles selected")
print('='*60)
for i, a in enumerate(articles):
    print(f"\n{i+1}. {a['title']}")
    print(f"   URL: {a['url']}")
    print(f"   Summary: {a['summary'][:120]}...")
