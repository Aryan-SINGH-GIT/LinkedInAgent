import os
import requests
from typing import Dict, Any
from agent.state import AgentState

def publish_node(state: AgentState) -> Dict[str, Any]:
    print("\nExecuting Publish Node...")
    
    if state.get("approval_status") != "approved":
        print("Cannot publish: status is not 'approved'")
        return {}

    draft = state.get("final_draft")
    if not draft:
        print("Cannot publish: No final draft content found.")
        return {}

    # LinkedIn API POST logic
    access_token = os.environ.get("LINKEDIN_ACCESS_TOKEN", "").strip()
    author_urn = os.environ.get("LINKEDIN_AUTHOR_URN", "").strip()

    if not access_token or not author_urn:
        print("\n" + "="*50)
        print("🚀 SIMULATING LINKEDIN PUBLISH (No API Keys Found)")
        print("="*50)
        print(f"[Mock Author]: {author_urn or 'Missing URN'}")
        print("-" * 50)
        print(draft)
        print("="*50 + "\n")
        print("Simulation Complete. Add LINKEDIN_ACCESS_TOKEN to .env for real posting.")
        return {}

    print("\n🚀 Publishing to LinkedIn via API...")
    
    # Pre-pend urn:li:person: if the user just provided their raw member ID
    if not author_urn.startswith("urn:li:"):
        author_urn = f"urn:li:person:{author_urn}"

    url = "https://api.linkedin.com/v2/ugcPosts"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }
    
    payload = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {
                    "text": draft
                },
                "shareMediaCategory": "NONE"
            }
        },
        "visibility": {
            "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"
        }
    }

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        print("✅ Successfully Published to LinkedIn!")
        print(f"Post API Response: {response.json()}")
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to publish to LinkedIn: {e}")
        if e.response is not None:
            print(f"API Details: {e.response.text}")
    
    return {}
