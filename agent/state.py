from typing import List, Optional, Any, Dict
from typing_extensions import TypedDict

class Article(TypedDict):
    title: str
    url: str
    summary: str
    content: Optional[str]

class AgentState(TypedDict):
    """The State of the LinkedIn Agent."""
    
    # Research Phase
    scraped_articles: List[Article]
    
    # Pick Phase
    selected_article_index: Optional[int]
    user_opinion: Optional[str]
    
    # Draft Phase (Hooks vs Body)
    draft_hooks: Optional[List[str]]
    draft_body: Optional[str]
    
    # Hook Selection Phase
    selected_hook_index: Optional[int]
    final_draft: Optional[str]
    
    # Approval & Rewrite Phase
    approval_status: Optional[str] # "approved", "rejected", "needs_rewrite"
    feedback: Optional[str]
    
    # Internal messaging control (e.g. keeping track of slack message timestamps to thread replies)
    slack_thread_ts: Optional[str]
    slack_channel: Optional[str]
