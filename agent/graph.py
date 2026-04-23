"""
LangGraph workflow for the LinkedIn Agent.

Nodes:
  research_node   → Scrapes articles
  pick_node       → HITL pause: sends articles to Slack
  draft_node      → Generates hooks + body via Groq
  hook_node       → HITL pause: sends hooks to Slack
  finalize_node   → Combines hook + body
  approval_node   → HITL pause: sends final draft to Slack
  rewrite_node    → Generates new draft based on feedback
  publish_node    → Posts to LinkedIn
"""

import os
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from agent.state import AgentState
from agent.nodes.research import research_node
from agent.nodes.draft import draft_node, rewrite_node
from agent.nodes.publish import publish_node
from agent.slack_bot import send_articles_and_wait, send_draft_and_wait, send_hooks_and_wait


def pick_node(state: AgentState) -> dict:
    print("Pick Node: Sending articles to Slack...")
    channel = os.environ.get("SLACK_CHANNEL_ID", "#linkedin-agent")
    articles = state.get("scraped_articles", [])

    selected_index, user_opinion = send_articles_and_wait(articles, channel)

    return {
        "selected_article_index": selected_index,
        "user_opinion": user_opinion,
        "slack_channel": channel,
    }


def hook_node(state: AgentState) -> dict:
    print("Hook Node: Sending hooks to Slack...")
    channel = state.get("slack_channel") or os.environ.get("SLACK_CHANNEL_ID")
    draft_body = state.get("draft_body", "")
    draft_hooks = state.get("draft_hooks", [])

    selected_hook_index = send_hooks_and_wait(draft_body, draft_hooks, channel)

    return {
        "selected_hook_index": selected_hook_index
    }


def finalize_node(state: AgentState) -> dict:
    print("Finalize Node: Combining selected hook and body...")
    body = state.get("draft_body", "")
    hooks = state.get("draft_hooks", [])
    hook_idx = state.get("selected_hook_index", 0)
    
    if 0 <= hook_idx < len(hooks):
        hook = hooks[hook_idx]
    else:
        hook = "Hook"
        
    final = f"{hook}\n\n{body}"
    return {"final_draft": final}


def approval_node(state: AgentState) -> dict:
    print("Approval Node: Sending final draft to Slack...")
    channel = state.get("slack_channel") or os.environ.get("SLACK_CHANNEL_ID")
    draft = state.get("final_draft", "")

    approval_status, feedback = send_draft_and_wait(draft, channel)

    return {
        "approval_status": approval_status,
        "feedback": feedback,
    }

def route_after_approval(state: AgentState) -> str:
    status = state.get("approval_status")
    if status == "approved":
        return "publish_node"
    elif status == "needs_rewrite":
        return "rewrite_node"
    return END

def build_graph():
    workflow = StateGraph(AgentState)

    # Nodes
    workflow.add_node("research_node", research_node)
    workflow.add_node("pick_node", pick_node)
    workflow.add_node("draft_node", draft_node)
    workflow.add_node("hook_node", hook_node)
    workflow.add_node("finalize_node", finalize_node)
    workflow.add_node("approval_node", approval_node)
    workflow.add_node("rewrite_node", rewrite_node)
    workflow.add_node("publish_node", publish_node)

    # Edges
    workflow.set_entry_point("research_node")
    workflow.add_edge("research_node", "pick_node")
    workflow.add_edge("pick_node", "draft_node")
    workflow.add_edge("draft_node", "hook_node")
    workflow.add_edge("hook_node", "finalize_node")
    workflow.add_edge("finalize_node", "approval_node")
    workflow.add_edge("rewrite_node", "approval_node")

    # Conditional routing
    workflow.add_conditional_edges(
        "approval_node",
        route_after_approval,
        {
            "publish_node": "publish_node",
            "rewrite_node": "rewrite_node",
            END: END,
        },
    )

    workflow.add_edge("publish_node", END)

    checkpointer = MemorySaver()
    return workflow.compile(checkpointer=checkpointer)
