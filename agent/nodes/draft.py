import os
import json
import re
from typing import Dict, Any, List
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from agent.state import AgentState

def draft_node(state: AgentState) -> Dict[str, Any]:
    print("Executing Draft Node...")
    
    if state.get("selected_article_index") is None:
        return {}

    articles = state.get("scraped_articles", [])
    selected_idx = state["selected_article_index"]
    article = articles[selected_idx]
    
    opinion = state.get("user_opinion", "No specific opinion provided.")
    
    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.7)
    
    # Load historical insights from the Measure phase!
    historical_rules = ""
    try:
        import json
        if os.path.exists("data/insights.json"):
            with open("data/insights.json", "r") as f:
                insights = json.load(f)
                if insights:
                    historical_rules = "\n\nCRITICAL HISTORICAL INSIGHTS (Apply these to your drafting):\n"
                    for i, insight in enumerate(insights):
                        historical_rules += f"- {insight.get('takeaway_style', '')}\n"
                        historical_rules += f"- {insight.get('takeaway_topic', '')}\n"
    except Exception as e:
        print(f"Could not load insights: {e}")

    sys_prompt = f"""You are an expert LinkedIn ghostwriter for a marketing leader focused on D2C branding and Indian startups.
You will be provided with an article summary and the user's personal perspective/opinion.
Your job is to write a highly engaging, professional yet conversational LinkedIn post that seamlessly weaves the user's opinion into the topic.
The post must be structured as strict JSON containing:
1. "hooks": A list of exactly 3 different short, punchy 'hook' lines.
2. "body": The main post content (string) discussing the article's insights. Keep paragraphs short (1-2 sentences). Add a suggestion for an image/graphic at the bottom.{historical_rules}

Return ONLY a valid JSON object matching this schema:
{{"hooks": ["hook 1", "hook 2", "hook 3"], "body": "post body text..."}}"""

    human_content = f"Article Title: {article['title']}\nArticle Summary: {article['summary']}\nUser Opinion: {opinion}"

    try:
        response = llm.invoke([
            SystemMessage(content=sys_prompt),
            HumanMessage(content=human_content)
        ])
        
        raw_json = response.content.strip()
        raw_json = re.sub(r"^```(?:json)?|```$", "", raw_json, flags=re.MULTILINE).strip()
        parsed = json.loads(raw_json)
        
        hooks = parsed.get("hooks", ["Hook 1", "Hook 2", "Hook 3"])
        body = parsed.get("body", "Failed to generate body.")
        print("Draft generated successfully.")
        return {"draft_hooks": hooks, "draft_body": body}
    except Exception as e:
        print(f"Error parsing draft JSON: {e}")
        return {"draft_hooks": ["Failed hook 1", "Failed hook 2", "Failed hook 3"], "draft_body": "Fallback."}

def rewrite_node(state: AgentState) -> Dict[str, Any]:
    print("Executing Rewrite Node...")
    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.7)
    
    final_draft = state.get("final_draft", "")
    feedback = state.get("feedback", "")
    
    sys_prompt = """You are an expert LinkedIn ghostwriter. 
You are given a current draft and some feedback from the user. 
Rewrite the entire draft incorporating their feedback. 
Output ONLY the rewritten text cleanly."""

    human_content = f"Current Draft:\n{final_draft}\n\nUser Feedback:\n{feedback}"
    
    response = llm.invoke([
        SystemMessage(content=sys_prompt),
        HumanMessage(content=human_content)
    ])
    
    print("Rewrite completed.")
    return {"final_draft": response.content}
