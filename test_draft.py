"""Quick test to verify Groq API key works and draft generation is functioning."""
import sys
sys.path.insert(0, ".")

from dotenv import load_dotenv
load_dotenv()

from agent.nodes.draft import draft_node
from agent.state import AgentState, Article

# Fake a minimal state
test_state: AgentState = {
    "scraped_articles": [
        Article(
            title="The Rise of D2C Beauty Brands in Tier 2 Cities",
            url="https://www.socialsamosa.com/dummy1",
            summary="An analysis of how internet penetration has fueled D2C beauty brand growth in smaller Indian cities.",
            content=None,
        )
    ],
    "selected_article_index": 0,
    "user_opinion": "I think most D2C brands are ignoring Tier 2 — there's a massive untapped opportunity there.",
    "draft_content": None,
    "approval_status": None,
    "feedback": None,
    "slack_thread_ts": None,
    "slack_channel": None,
}

print("Calling Groq via draft_node...\n")
result = draft_node(test_state)
print("=" * 60)
print(result["draft_content"])
print("=" * 60)
print("\nGroq test PASSED")
