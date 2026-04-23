"""
Slack Bot for the LinkedIn Agent.
"""

import os
import threading
from typing import Optional
from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

load_dotenv()

_shared = {
    "selected_article_index": None,
    "user_opinion": None,
    "selected_hook_index": None,
    "approval_status": None,  # "approved" | "needs_rewrite"
    "feedback": None,
    "channel": None,
}
_pick_event = threading.Event()
_hook_event = threading.Event()
_approval_event = threading.Event()

app: Optional[App] = None


def _article_blocks(articles: list) -> list:
    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "📰 LinkedIn Agent – Pick an Article", "emoji": True},
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "Here are the top marketing articles from the past 30 days. Pick the one you'd like to turn into a LinkedIn post:",
            },
        },
        {"type": "divider"},
    ]
    for i, article in enumerate(articles):
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*{i + 1}. <{article['url']}|{article['title']}>*\n{article['summary']}",
                },
                "accessory": {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "✅ Select This", "emoji": True},
                    "value": str(i),
                    "action_id": f"select_article_{i}",
                    "style": "primary",
                },
            }
        )
        blocks.append({"type": "divider"})
    return blocks


def _hook_blocks(body: str, hooks: list) -> list:
    chunks = [body[i : i + 2900] for i in range(0, len(body), 2900)]
    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "🎯 Select a Hook", "emoji": True},
        },
        {"type": "divider"},
    ]
    for chunk in chunks:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": chunk}})
    
    blocks.append({"type": "divider"})
    blocks.append({
        "type": "section",
        "text": {"type": "mrkdwn", "text": "*Select one of the hooks below to combine with the body:*"}
    })
    
    for i, hook in enumerate(hooks):
        blocks.append(
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Hook {i + 1}*\n{hook}"},
                "accessory": {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "Select", "emoji": True},
                    "value": str(i),
                    "action_id": f"select_hook_{i}",
                    "style": "primary",
                },
            }
        )
        blocks.append({"type": "divider"})
    return blocks


def _opinion_modal(article_index: int, article_title: str) -> dict:
    return {
        "type": "modal",
        "callback_id": "opinion_modal",
        "title": {"type": "plain_text", "text": "Your Take 💭", "emoji": True},
        "submit": {"type": "plain_text", "text": "Generate Draft", "emoji": True},
        "close": {"type": "plain_text", "text": "Back", "emoji": True},
        "private_metadata": str(article_index),
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"You selected:\n*{article_title}*\n\nShare your perspective on this topic. Groq will weave it into your LinkedIn post.",
                },
            },
            {
                "type": "input",
                "block_id": "opinion_block",
                "label": {"type": "plain_text", "text": "Your opinion / angle on this topic", "emoji": True},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "opinion_input",
                    "multiline": True,
                    "placeholder": {
                        "type": "plain_text",
                        "text": "e.g. I think D2C brands are over-investing in performance marketing...",
                    },
                },
            },
        ],
    }

def _draft_blocks(draft: str) -> list:
    chunks = [draft[i : i + 2900] for i in range(0, len(draft), 2900)]
    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "✍️ LinkedIn Final Draft – Ready for Review", "emoji": True},
        },
        {"type": "divider"},
    ]
    for chunk in chunks:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": chunk}})
    blocks += [
        {"type": "divider"},
        {
            "type": "actions",
            "block_id": "approval_actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "🚀 Approve & Post", "emoji": True},
                    "style": "primary",
                    "value": "approved",
                    "action_id": "approve_post",
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "🔄 Rewrite with Feedback", "emoji": True},
                    "value": "needs_rewrite",
                    "action_id": "rewrite_post",
                },
            ],
        },
    ]
    return blocks


def _rewrite_modal() -> dict:
    return {
        "type": "modal",
        "callback_id": "feedback_modal",
        "title": {"type": "plain_text", "text": "Rewrite Feedback ✏️", "emoji": True},
        "submit": {"type": "plain_text", "text": "Rewrite", "emoji": True},
        "close": {"type": "plain_text", "text": "Cancel", "emoji": True},
        "blocks": [
            {
                "type": "input",
                "block_id": "feedback_block",
                "label": {
                    "type": "plain_text",
                    "text": "What would you like changed?",
                    "emoji": True,
                },
                "element": {
                    "type": "plain_text_input",
                    "action_id": "feedback_input",
                    "multiline": True,
                    "placeholder": {
                        "type": "plain_text",
                        "text": "e.g. Make it punchier, remove the third bullet point, add a CTA asking people to comment...",
                    },
                },
            }
        ],
    }


def handle_article_selection(ack, body, client, action):
    ack()
    article_index = int(action["value"])
    articles = _shared.get("articles", [])
    article_title = articles[article_index]["title"] if articles else f"Article {article_index + 1}"
    
    client.views_open(
        trigger_id=body["trigger_id"],
        view=_opinion_modal(article_index, article_title),
    )

def handle_opinion_submission(ack, body, view, client):
    ack()
    article_index = int(view["private_metadata"])
    opinion = view["state"]["values"]["opinion_block"]["opinion_input"]["value"]

    _shared["selected_article_index"] = article_index
    _shared["user_opinion"] = opinion
    _pick_event.set()

    channel = _shared.get("channel")
    if channel:
        client.chat_postMessage(
            channel=channel,
            text=f"✅ Got it! Generating drafts with your angle...",
        )

def handle_hook_selection(ack, body, client, action):
    ack()
    _shared["selected_hook_index"] = int(action["value"])
    _hook_event.set()
    channel = _shared.get("channel")
    if channel:
        client.chat_postMessage(
            channel=channel,
            text=f"✅ Compiling final draft...",
        )

def handle_approve(ack, body, client):
    ack()
    _shared["approval_status"] = "approved"
    _shared["feedback"] = None
    _approval_event.set()
    channel = _shared.get("channel")
    if channel:
        client.chat_postMessage(channel=channel, text="🚀 Approved! Publishing to LinkedIn now...")

def handle_rewrite(ack, body, client):
    ack()
    client.views_open(trigger_id=body["trigger_id"], view=_rewrite_modal())

def handle_feedback_submission(ack, body, view, client):
    ack()
    feedback = view["state"]["values"]["feedback_block"]["feedback_input"]["value"]
    _shared["approval_status"] = "needs_rewrite"
    _shared["feedback"] = feedback
    _approval_event.set()
    channel = _shared.get("channel")
    if channel:
        client.chat_postMessage(
            channel=channel,
            text="🔄 Got your feedback. Rewriting the draft now...",
        )


def send_articles_and_wait(articles: list, channel: str) -> tuple[int, str]:
    assert app is not None, "Call start_slack_bot() before using the bot."
    _shared["articles"] = articles
    _shared["channel"] = channel
    _pick_event.clear()
    app.client.chat_postMessage(
        channel=channel,
        text="📰 New articles are ready for review!",
        blocks=_article_blocks(articles),
    )
    print(f"Sent {len(articles)} articles to Slack channel {channel}. Waiting for user selection...")
    _pick_event.wait()
    return _shared["selected_article_index"], _shared["user_opinion"]

def send_hooks_and_wait(draft_body: str, draft_hooks: list, channel: str) -> int:
    assert app is not None, "Call start_slack_bot() before using the bot."
    _shared["channel"] = channel
    _hook_event.clear()
    app.client.chat_postMessage(
        channel=channel,
        text="🎯 Hooks are ready for selection!",
        blocks=_hook_blocks(draft_body, draft_hooks),
    )
    print("Sent hooks to Slack. Waiting for selection...")
    _hook_event.wait()
    return _shared["selected_hook_index"]

def send_draft_and_wait(draft: str, channel: str) -> tuple[str, Optional[str]]:
    assert app is not None, "Call start_slack_bot() before using the bot."
    _shared["channel"] = channel
    _approval_event.clear()
    app.client.chat_postMessage(
        channel=channel,
        text="✍️ final draft ready for your review!",
        blocks=_draft_blocks(draft),
    )
    print(f"Sent draft to Slack channel {channel}. Waiting for approval...")
    _approval_event.wait()
    return _shared["approval_status"], _shared.get("feedback")


def _register_handlers(bolt_app: App) -> None:
    for i in range(10): # support up to 10 articles/hooks dynamically
        bolt_app.action({f"action_id": f"select_article_{i}"})(handle_article_selection)
        bolt_app.action({f"action_id": f"select_hook_{i}"})(handle_hook_selection)

    bolt_app.action("approve_post")(handle_approve)
    bolt_app.action("rewrite_post")(handle_rewrite)
    bolt_app.view("opinion_modal")(handle_opinion_submission)
    bolt_app.view("feedback_modal")(handle_feedback_submission)

def start_slack_bot() -> None:
    global app
    app = App(token=os.environ["SLACK_BOT_TOKEN"])
    _register_handlers(app)

    handler = SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"])
    thread = threading.Thread(target=handler.connect, daemon=True)
    thread.start()
    import time; time.sleep(1)
    print("Slack bot connected in background thread.")
