"""Hardened Office document generators (DOCX, XLSX, PPTX, CSV).

Fixes v6 bugs:
- Handles stringified JSON, plain string lists, single dicts, and Markdown `content`
  without raising `AttributeError: 'str' object has no attribute 'get'`.
- Auto-repairs truncated extensions like `.d` -> `.docx` so Word opens cleanly.
- Falls back gracefully if a Word table style is unavailable.
"""

from __future__ import annotations

import ast
import csv
import json
import os
from typing import Any


def coerce_payload(value: Any) -> Any:
    """Parse JSON or Python literal strings safely into structured objects."""
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        return []
    if (stripped.startswith("{") and stripped.endswith("}")) or (
        stripped.startswith("[") and stripped.endswith("]")
    ):
        try:
            return json.loads(stripped)
        except Exception:
            try:
                return ast.literal_eval(stripped)
            except Exception:
                return value
    return value


def _resolve_output_path(path: str, expected_ext: str) -> str:
    expanded = os.path.abspath(os.path.expanduser(os.path.expandvars(path.strip())))
    root, ext = os.path.splitext(expanded)
    # Fix truncated extensions like `.d` -> `.docx`
    if not ext or (expected_ext.startswith(ext.lower()) and ext.lower() != expected_ext):
        expanded = root + expected_ext
    os.makedirs(os.path.dirname(expanded) or ".", exist_ok=True)
    return expanded


def _normalize_sections(sections: Any, content: str = "") -> list[dict[str, Any]]:
    parsed = coerce_payload(sections)
    if isinstance(parsed, dict):
        parsed = [parsed]
    elif isinstance(parsed, str):
        parsed = [{"heading": "", "body": parsed}]
    elif not isinstance(parsed, list):
        parsed = []

    out: list[dict[str, Any]] = []
    for item in parsed:
        item = coerce_payload(item)
        if isinstance(item, dict):
            out.append(item)
        elif isinstance(item, str) and item.strip():
            out.append({"heading": "", "body": item.strip()})
        elif item is not None:
            out.append({"heading": "", "body": str(item)})

    if not out and content.strip():
        out = _markdown_to_sections(content)
    return out


def _markdown_to_sections(content: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    current_heading = ""
    current_lines: list[str] = []
    for line in content.splitlines():
        s = line.strip()
        if s.startswith("#"):
            if current_heading or current_lines:
                sections.append(
                    {"heading": current_heading, "body": "\n".join(current_lines).strip()}
                )
            current_heading = s.lstrip("#").strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_heading or current_lines:
        sections.append(
            {"heading": current_heading, "body": "\n".join(current_lines).strip()}
        )
    return sections


def create_docx(
    path: str,
    title: str = "",
    sections: Any = None,
    content: str = "",
    tables: Any = None,
) -> str:
    """Create a formatted Word (.docx) document without crashing on string inputs."""
    from docx import Document

    out_path = _resolve_output_path(path, ".docx")
    doc = Document()

    if title.strip():
        doc.add_heading(title.strip(), level=0)

    for sec in _normalize_sections(sections, content=content):
        heading = str(sec.get("heading") or sec.get("title") or "").strip()
        level = int(sec.get("level") or 1)
        level = max(1, min(4, level))
        if heading:
            doc.add_heading(heading, level=level)

        body = sec.get("body") or sec.get("text") or sec.get("content") or ""
        if isinstance(body, list):
            for line in body:
                txt = str(line).strip()
                if txt:
                    doc.add_paragraph(txt)
        elif str(body).strip():
            for para in str(body).split("\n\n"):
                if para.strip():
                    doc.add_paragraph(para.strip())

        bullets = coerce_payload(sec.get("bullets") or [])
        if isinstance(bullets, str):
            bullets = [b.strip("-* ").strip() for b in bullets.splitlines() if b.strip()]
        if isinstance(bullets, list):
            for b in bullets:
                if str(b).strip():
                    doc.add_paragraph(str(b).strip(), style="List Bullet")

    parsed_tables = coerce_payload(tables)
    if isinstance(parsed_tables, dict):
        parsed_tables = [parsed_tables]
    if isinstance(parsed_tables, list):
        for tbl in parsed_tables:
            tbl = coerce_payload(tbl)
            if not isinstance(tbl, dict):
                continue
            headers = tbl.get("headers") or []
            rows = tbl.get("rows") or []
            cols = max(len(headers), max((len(r) for r in rows), default=0))
            if cols == 0:
                continue
            table = doc.add_table(rows=1 + len(rows), cols=cols)
            try:
                table.style = "Table Grid"
            except Exception:
                pass
            for c_idx, h in enumerate(headers[:cols]):
                table.rows[0].cells[c_idx].text = str(h)
            for r_idx, row in enumerate(rows, start=1):
                if isinstance(row, (list, tuple)):
                    for c_idx, val in enumerate(row[:cols]):
                        table.rows[r_idx].cells[c_idx].text = str(val)

    doc.save(out_path)
    return out_path


def create_xlsx(path: str, sheets: Any = None, rows: Any = None, title: str = "Sheet1") -> str:
    """Create an Excel (.xlsx) workbook with resilient input coercion."""
    from openpyxl import Workbook

    out_path = _resolve_output_path(path, ".xlsx")
    wb = Workbook()
    parsed_sheets = coerce_payload(sheets)

    if isinstance(parsed_sheets, list) and parsed_sheets:
        for idx, sh in enumerate(parsed_sheets):
            sh = coerce_payload(sh)
            if not isinstance(sh, dict):
                continue
            ws = wb.active if idx == 0 else wb.create_sheet()
            ws.title = str(sh.get("name") or f"Sheet{idx + 1}")[:31]
            for row in sh.get("rows") or []:
                if isinstance(row, (list, tuple)):
                    ws.append(list(row))
                else:
                    ws.append([str(row)])
    else:
        ws = wb.active
        ws.title = (title or "Sheet1")[:31]
        parsed_rows = coerce_payload(rows) or []
        if isinstance(parsed_rows, list):
            for row in parsed_rows:
                if isinstance(row, (list, tuple)):
                    ws.append(list(row))
                else:
                    ws.append([str(row)])

    wb.save(out_path)
    return out_path


def create_pptx(path: str, title: str = "", slides: Any = None) -> str:
    """Create a PowerPoint (.pptx) presentation with resilient input coercion."""
    from pptx import Presentation

    out_path = _resolve_output_path(path, ".pptx")
    prs = Presentation()

    if title.strip():
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = title.strip()

    parsed_slides = coerce_payload(slides)
    if isinstance(parsed_slides, dict):
        parsed_slides = [parsed_slides]
    elif isinstance(parsed_slides, str):
        parsed_slides = [{"title": title or "Slide 1", "bullets": [parsed_slides]}]

    if isinstance(parsed_slides, list):
        for s in parsed_slides:
            s = coerce_payload(s)
            if isinstance(s, str):
                s = {"title": s, "bullets": []}
            if not isinstance(s, dict):
                continue
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = str(s.get("title") or "")
            body_tf = slide.placeholders[1].text_frame
            bullets = s.get("bullets") or s.get("body") or []
            if isinstance(bullets, str):
                bullets = [bullets]
            for idx, b in enumerate(bullets):
                p = body_tf.paragraphs[0] if idx == 0 else body_tf.add_paragraph()
                p.text = str(b)

    prs.save(out_path)
    return out_path


def write_csv(path: str, rows: Any, headers: Any = None) -> str:
    """Write a CSV file cleanly."""
    out_path = _resolve_output_path(path, ".csv")
    parsed_headers = coerce_payload(headers)
    parsed_rows = coerce_payload(rows) or []
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if isinstance(parsed_headers, list) and parsed_headers:
            writer.writerow(parsed_headers)
        if isinstance(parsed_rows, list):
            for r in parsed_rows:
                writer.writerow(r if isinstance(r, (list, tuple)) else [r])
    return out_path
