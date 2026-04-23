import os
import json
import re
from typing import Dict, Any
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage

load_dotenv()

def ensure_data_dir():
    if not os.path.exists("data"):
        os.makedirs("data")
    if not os.path.exists("data/insights.json"):
        with open("data/insights.json", "w") as f:
            json.dump([], f)

def append_insight(insight: dict):
    with open("data/insights.json", "r") as f:
        data = json.load(f)
    data.append(insight)
    with open("data/insights.json", "w") as f:
        json.dump(data[-10:], f, indent=4)  # keep max 10 latest insights

def analyze_post():
    print("====================================")
    print("LinkedIn Post Analytics Engine")
    print("====================================")
    print("Paste your past LinkedIn post text below (Type END on a new line and press enter to finish):")
    
    lines = []
    while True:
        line = input()
        if line.strip() == "END":
            break
        lines.append(line)
        
    post_text = "\n".join(lines)
    
    likes = input("Enter number of Likes: ")
    comments = input("Enter number of Comments: ")
    
    print("\n[Analyzing via Groq...]")
    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.7)
    
    sys_prompt = """You are an expert LinkedIn Analytics Director.
Evaluate the provided LinkedIn post based on its engagement data.
Provide a strict JSON output matching this exact schema:
1. "score": An integer from 1 to 10 rating the performance.
2. "color": "Green" (8-10), "Yellow" (7), or "Red" (1-6).
3. "takeaway_topic": A 1-sentence insight about what TOPIC resonated or failed.
4. "takeaway_style": A 1-sentence insight about what WRITING FORMAT or STYLE worked or failed (e.g. Hooks, spacing, tone).

Return ONLY the valid JSON object."""

    human_content = f"Post Text:\n{post_text}\n\nEngagement:\nLikes: {likes}\nComments: {comments}"

    try:
        response = llm.invoke([
            SystemMessage(content=sys_prompt),
            HumanMessage(content=human_content)
        ])
        
        raw_json = response.content.strip()
        raw_json = re.sub(r"^```(?:json)?|```$", "", raw_json, flags=re.MULTILINE).strip()
        parsed = json.loads(raw_json)
        
        ensure_data_dir()
        append_insight(parsed)
        
        print("\n[Analysis Complete & Saved to Memory!]")
        print(f"Grade: {parsed.get('score')}/10 ({parsed.get('color')})")
        print(f"Topic Insight: {parsed.get('takeaway_topic')}")
        print(f"Style Insight: {parsed.get('takeaway_style')}")
        print("\nThese insights will automatically be applied to your future drafts!")
        
    except Exception as e:
        print(f"Failed to analyze post: {e}")

if __name__ == "__main__":
    analyze_post()
