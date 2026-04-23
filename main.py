"""
main.py – Entry point for the LinkedIn Agent.

Run with:
    python main.py

What it does:
  1. Starts the Slack bot in a background thread (Socket Mode)
  2. Kicks off the LangGraph workflow with a unique thread_id
  3. The graph will pause twice at Slack HITL nodes and resume when you respond
"""

import os
import uuid
from dotenv import load_dotenv

load_dotenv()

from agent.slack_bot import start_slack_bot
from agent.graph import build_graph

def main():
    print("="*60)
    print("  🚀  LinkedIn Agent Starting...")
    print("="*60)
    
    # 1. Start Slack bot in background
    start_slack_bot()
    
    # 2. Build and compile the LangGraph
    graph = build_graph()
    
    # 3. Each run gets a unique thread_id so state is checkpointed independently
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    
    print(f"\nStarting new workflow run | thread_id={thread_id}")
    print("Waiting for graph to complete...\n")
    
    # 4. Invoke the graph with an empty initial state
    #    The graph will block at pick_node and approval_node while Slack events arrive
    final_state = graph.invoke({}, config)
    
    print("\n" + "="*60)
    print("  ✅  Workflow complete!")
    if final_state.get("approval_status") == "approved":
        print("  Post was published to LinkedIn.")
    else:
        print(f"  Final status: {final_state.get('approval_status', 'unknown')}")
    print("="*60)

if __name__ == "__main__":
    main()
