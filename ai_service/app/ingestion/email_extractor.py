from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from app.config import settings
from app.ingestion.doc_extractor import _extract_entities, recursive_split


def ingest_emails(emails_dir: Path | None = None) -> List[Dict[str, Any]]:
    target_dir = emails_dir or settings.EMAILS_DIR
    emails_file = target_dir / "emails.json"
    attachments_dir = target_dir / "attachments"
    if not emails_file.exists():
        return []

    with emails_file.open("r", encoding="utf-8") as f:
        emails = json.load(f)

    chunks: List[Dict[str, Any]] = []
    for item in emails:
        email_id = item["email_id"]
        thread_id = item.get("thread_id", "")
        ts = item.get("timestamp_utc", "")
        sender = item.get("sender", "")
        recipients = ", ".join(item.get("recipients", []))
        cc = ", ".join(item.get("cc", []))
        subject = item.get("subject", "")
        body = item.get("body", "").strip()
        attachments = item.get("attachments", []) or []

        att_texts: List[str] = []
        for att_name in attachments:
            att_path = attachments_dir / att_name
            if att_path.exists():
                att_raw = att_path.read_text(encoding="utf-8", errors="replace").strip()
                att_texts.append(f"\n[ATTACHMENT: {att_name}]\n{att_raw}")

        header = (
            f"Email ID: {email_id} | Thread: {thread_id} | Date: {ts}\n"
            f"From: {sender}\nTo: {recipients}"
        )
        if cc:
            header += f"\nCC: {cc}"
        header += f"\nSubject: {subject}"
        if attachments:
            header += f"\nAttachments: {', '.join(attachments)}"

        full_body = f"{header}\n\n{body}"
        if att_texts:
            full_body += "\n" + "\n".join(att_texts)

        parts = recursive_split(full_body, chunk_size=1800, overlap=200)
        for part_idx, part in enumerate(parts):
            source_id = f"email:{email_id}" if part_idx == 0 else f"email:{email_id}:{part_idx}"
            chunks.append(
                {
                    "source_id": source_id,
                    "citation": f"[EMAIL: {email_id}]",
                    "source_type": "email",
                    "title": f"{email_id}: {subject}",
                    "filename": "emails.json",
                    "record_id": email_id,
                    "page_number": None,
                    "line_number": None,
                    "timestamp_utc": ts,
                    "content": part,
                    "search_text": part,
                    "metadata": {
                        "email_id": email_id,
                        "thread_id": thread_id,
                        "sender": sender,
                        "recipients": item.get("recipients", []),
                        "cc": item.get("cc", []),
                        "subject": subject,
                        "attachments": attachments,
                        "part_index": part_idx,
                        "entities": _extract_entities(part),
                    },
                }
            )
    return chunks
