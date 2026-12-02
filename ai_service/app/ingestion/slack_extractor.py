from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from app.config import settings
from app.ingestion.doc_extractor import _extract_entities


def ingest_slack(slack_dir: Path | None = None) -> List[Dict[str, Any]]:
    target_dir = slack_dir or settings.SLACK_DIR
    users_file = target_dir / "users.json"
    channels_file = target_dir / "channels.json"
    msgs_file = target_dir / "messages.json"
    if not msgs_file.exists():
        return []

    users_map: Dict[str, Dict[str, Any]] = {}
    if users_file.exists():
        with users_file.open("r", encoding="utf-8") as f:
            for u in json.load(f):
                users_map[u["user_id"]] = u

    channels_map: Dict[str, Dict[str, Any]] = {}
    if channels_file.exists():
        with channels_file.open("r", encoding="utf-8") as f:
            for c in json.load(f):
                channels_map[c["channel_id"]] = c

    with msgs_file.open("r", encoding="utf-8") as f:
        messages = json.load(f)

    chunks: List[Dict[str, Any]] = []
    for msg in messages:
        msg_id = msg["message_id"]
        ch_id = msg.get("channel_id", "")
        ch_name = msg.get("channel_name", channels_map.get(ch_id, {}).get("channel_name", ch_id))
        ch_topic = channels_map.get(ch_id, {}).get("topic", "")
        u_id = msg.get("user_id", "")
        user = users_map.get(u_id, {})
        sender_name = user.get("name", msg.get("emp_id", u_id))
        sender_role = user.get("role", "")
        sender_dept = user.get("department", "")
        emp_id = msg.get("emp_id") or user.get("emp_id", "")
        ts = msg.get("timestamp_utc", "")
        thread_ts = msg.get("thread_ts", "")
        is_reply = msg.get("is_thread_reply", False)
        text = msg.get("text", "").strip()

        formatted = (
            f"Slack Message {msg_id} in {ch_name} ({ts})\n"
            f"Author: {sender_name} ({emp_id}, {sender_role}, {sender_dept})\n"
            f"Thread: {thread_ts} | Reply: {is_reply}\n"
            f"Message: {text}"
        )
        entities = _extract_entities(formatted)
        if emp_id and emp_id not in entities:
            entities.append(emp_id)

        chunks.append(
            {
                "source_id": f"slack:{msg_id}",
                "citation": f"[SLACK: {msg_id}]",
                "source_type": "slack",
                "title": f"{msg_id} ({ch_name}) — {sender_name}",
                "filename": "messages.json",
                "record_id": msg_id,
                "page_number": None,
                "line_number": None,
                "timestamp_utc": ts,
                "content": formatted,
                "search_text": f"{formatted}\nChannel Topic: {ch_topic}",
                "metadata": {
                    "message_id": msg_id,
                    "channel_id": ch_id,
                    "channel_name": ch_name,
                    "user_id": u_id,
                    "emp_id": emp_id,
                    "sender_name": sender_name,
                    "sender_role": sender_role,
                    "department": sender_dept,
                    "thread_ts": thread_ts,
                    "is_thread_reply": is_reply,
                    "entities": sorted(set(entities)),
                },
            }
        )
    return chunks
