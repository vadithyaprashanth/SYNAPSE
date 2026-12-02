from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

import docx
import pymupdf as fitz  # PyMuPDF

from app.config import settings


def recursive_split(text: str, chunk_size: int = 1200, overlap: int = 200) -> List[str]:
    """Split text cleanly along paragraph, line, or sentence boundaries."""
    cleaned = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    n = len(cleaned)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            # Prefer paragraph break, then newline, then sentence boundary, then space
            split_pos = -1
            for sep in ("\n\n", "\n", ". ", "; ", " "):
                pos = cleaned.rfind(sep, start + int(chunk_size * 0.4), end)
                if pos != -1:
                    split_pos = pos + len(sep)
                    break
            if split_pos > start:
                end = split_pos
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def _extract_entities(text: str) -> List[str]:
    patterns = [
        r"\bEMP-\d{3}\b",
        r"\bCR-\d{3}\b",
        r"\bTXN-\d{5}\b",
        r"\bPAY-\d{4}\b",
        r"\bINC-\d{4}-\d{3}\b",
        r"\bSTR-\d{3}\b",
        r"\bOVR-\d{3}\b",
        r"\bPRJ-\d{2}\b",
        r"\bAG-\d{2}\b",
        r"\bPERM-\d{4}\b",
        r"\bVWR-\d{4}\b",
    ]
    found: set[str] = set()
    for pat in patterns:
        found.update(re.findall(pat, text))
    return sorted(found)


def _extract_pdf(path: Path) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    doc = fitz.open(path)
    try:
        total_pages = len(doc)
        for page_idx in range(total_pages):
            page_num = page_idx + 1
            raw_text = doc[page_idx].get_text("text") or ""
            raw_text = raw_text.strip()
            if not raw_text:
                continue
            parts = recursive_split(raw_text, settings.CHUNK_SIZE_CHARS, settings.CHUNK_OVERLAP_CHARS)
            for part_idx, part in enumerate(parts):
                source_id = f"doc:{path.name}:p{page_num}:{part_idx}"
                citation = f"[DOC: {path.name}#p{page_num}]"
                chunks.append(
                    {
                        "source_id": source_id,
                        "citation": citation,
                        "source_type": "document",
                        "title": f"{path.name} (Page {page_num})",
                        "filename": path.name,
                        "record_id": None,
                        "page_number": page_num,
                        "line_number": None,
                        "timestamp_utc": None,
                        "content": part,
                        "search_text": f"Document: {path.name} | Page {page_num}/{total_pages}\n{part}",
                        "metadata": {
                            "file_type": "pdf",
                            "total_pages": total_pages,
                            "part_index": part_idx,
                            "entities": _extract_entities(part),
                        },
                    }
                )
    finally:
        doc.close()
    return chunks


def _extract_docx(path: Path) -> List[Dict[str, Any]]:
    doc = docx.Document(str(path))
    blocks: List[str] = []
    for para in doc.paragraphs:
        t = para.text.strip()
        if t:
            if para.style and para.style.name and "Heading" in para.style.name:
                blocks.append(f"## {t}")
            else:
                blocks.append(t)
    for table in doc.tables:
        rows_txt = []
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                rows_txt.append(" | ".join(cells))
        if rows_txt:
            blocks.append("\n".join(rows_txt))

    full_text = "\n\n".join(blocks)
    # Group into logical ~1800-char pages for stable #pN citations
    sections = recursive_split(full_text, chunk_size=1800, overlap=150)
    chunks: List[Dict[str, Any]] = []
    for idx, sec in enumerate(sections, start=1):
        sub_parts = recursive_split(sec, settings.CHUNK_SIZE_CHARS, settings.CHUNK_OVERLAP_CHARS)
        for part_idx, part in enumerate(sub_parts):
            source_id = f"doc:{path.name}:p{idx}:{part_idx}"
            citation = f"[DOC: {path.name}#p{idx}]"
            chunks.append(
                {
                    "source_id": source_id,
                    "citation": citation,
                    "source_type": "document",
                    "title": f"{path.name} (Section {idx})",
                    "filename": path.name,
                    "record_id": None,
                    "page_number": idx,
                    "line_number": None,
                    "timestamp_utc": None,
                    "content": part,
                    "search_text": f"Document: {path.name} | Section {idx}\n{part}",
                    "metadata": {
                        "file_type": "docx",
                        "total_sections": len(sections),
                        "part_index": part_idx,
                        "entities": _extract_entities(part),
                    },
                }
            )
    return chunks


def _extract_text_or_md(path: Path) -> List[Dict[str, Any]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    # Split into logical sections by markdown headings or ~40-line blocks
    sections: List[Dict[str, Any]] = []
    curr_lines: List[str] = []
    curr_start = 1
    curr_heading = path.name

    for ln_num, line in enumerate(lines, start=1):
        is_heading = bool(re.match(r"^#{1,3}\s+", line))
        if is_heading and curr_lines and sum(len(x) for x in curr_lines) > 300:
            sections.append(
                {
                    "heading": curr_heading,
                    "start_line": curr_start,
                    "end_line": ln_num - 1,
                    "text": "\n".join(curr_lines).strip(),
                }
            )
            curr_lines = [line]
            curr_start = ln_num
            curr_heading = line.lstrip("# ").strip()
        else:
            if is_heading and not curr_lines:
                curr_heading = line.lstrip("# ").strip()
            curr_lines.append(line)

    if curr_lines:
        sections.append(
            {
                "heading": curr_heading,
                "start_line": curr_start,
                "end_line": len(lines),
                "text": "\n".join(curr_lines).strip(),
            }
        )

    chunks: List[Dict[str, Any]] = []
    for sec_idx, sec in enumerate(sections, start=1):
        if not sec["text"]:
            continue
        sub_parts = recursive_split(sec["text"], settings.CHUNK_SIZE_CHARS, settings.CHUNK_OVERLAP_CHARS)
        for part_idx, part in enumerate(sub_parts):
            source_id = f"doc:{path.name}:p{sec_idx}:{part_idx}"
            citation = f"[DOC: {path.name}#p{sec_idx}]"
            chunks.append(
                {
                    "source_id": source_id,
                    "citation": citation,
                    "source_type": "document",
                    "title": f"{path.name} — {sec['heading']}",
                    "filename": path.name,
                    "record_id": None,
                    "page_number": sec_idx,
                    "line_number": sec["start_line"],
                    "timestamp_utc": None,
                    "content": part,
                    "search_text": f"Document: {path.name} | Section {sec_idx}: {sec['heading']}\n{part}",
                    "metadata": {
                        "file_type": path.suffix.lstrip("."),
                        "section_heading": sec["heading"],
                        "start_line": sec["start_line"],
                        "end_line": sec["end_line"],
                        "part_index": part_idx,
                        "entities": _extract_entities(part),
                    },
                }
            )
    return chunks


def ingest_documents(docs_dir: Path | None = None) -> List[Dict[str, Any]]:
    target_dir = docs_dir or settings.DOCS_DIR
    all_chunks: List[Dict[str, Any]] = []
    if not target_dir.exists():
        return all_chunks

    for path in sorted(target_dir.iterdir()):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext == ".pdf":
            all_chunks.extend(_extract_pdf(path))
        elif ext == ".docx":
            all_chunks.extend(_extract_docx(path))
        elif ext in {".md", ".txt"}:
            all_chunks.extend(_extract_text_or_md(path))
    return all_chunks
