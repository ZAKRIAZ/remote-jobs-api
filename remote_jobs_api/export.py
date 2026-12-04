"""Write Remote Jobs Scraper rows to CSV, JSON or a Markdown table (standard library only)."""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Dict, Iterable, List, Optional, Sequence, TextIO, Union

# The actor's 31 output columns, in its own export order (dataset schema of build 0.1.74).
COLUMNS = (
    "title",
    "company",
    "location",
    "remote",
    "salary_min",
    "salary_max",
    "salary_currency",
    "salary_interval",
    "salary_source",
    "url",
    "source_board",
    "posted_at",
    "tags",
    "description_snippet",
    "description",
    "scraped_at",
    "actor_build",
    "actor_run_id",
    "seniority",
    "job_type",
    "company_logo",
    "apply_url",
    "expires_at",
    "timezone_restrictions",
    "also_on_boards",
    "job_id",
    "salary_text",
    "visa_sponsorship",
    "visa_sponsorship_evidence",
    "relocation_assistance",
    "relocation_assistance_evidence",
)

LIST_SEPARATOR = "; "


def cell(value: Any) -> str:
    """One CSV cell: lists joined with ``; ``, booleans as true/false, ``None`` as empty."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return LIST_SEPARATOR.join(cell(v) for v in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def columns_for(items: Sequence[Dict[str, Any]], columns: Optional[Sequence[str]] = None) -> List[str]:
    """``columns`` as given, else the actor's column order plus any new keys the rows carry."""
    if columns:
        return list(columns)
    out = list(COLUMNS)
    seen = set(out)
    for item in items:
        for key in item:
            if key not in seen:
                seen.add(key)
                out.append(key)
    return out


def write_csv(
    items: Iterable[Dict[str, Any]],
    target: Union[str, TextIO],
    columns: Optional[Sequence[str]] = None,
) -> int:
    """Write rows to a CSV file path or an open text file; returns the number of rows.

    With no rows the file still gets its header line, so a scheduled job always
    produces a well-formed (possibly empty) CSV.
    """
    rows = list(items)
    header = columns_for(rows, columns)

    def _write(handle: TextIO) -> None:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow([cell(row.get(col)) for col in header])

    if isinstance(target, str):
        with open(target, "w", newline="", encoding="utf-8") as handle:
            _write(handle)
    else:
        _write(target)
    return len(rows)


def to_csv_string(items: Iterable[Dict[str, Any]], columns: Optional[Sequence[str]] = None) -> str:
    buffer = io.StringIO()
    write_csv(items, buffer, columns)
    return buffer.getvalue()


def write_json(items: Iterable[Dict[str, Any]], target: Union[str, TextIO]) -> int:
    rows = list(items)
    text = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    if isinstance(target, str):
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        target.write(text)
    return len(rows)


def _md(text: Any) -> str:
    """Make a value safe inside a Markdown table cell."""
    value = cell(text).replace("\r", " ").replace("\n", " ").strip()
    return value.replace("\\", "\\\\").replace("|", "\\|")


def markdown_table(items: Iterable[Dict[str, Any]], limit: int = 20) -> str:
    """A Markdown table of the first ``limit`` rows (posted, job link, company, location, salary, board)."""
    rows = list(items)
    lines = [
        "| Posted | Job | Company | Location | Salary | Board |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows[: max(0, limit)]:
        title = _md(row.get("title")) or "(untitled)"
        url = str(row.get("url") or "")
        if url.startswith(("https://", "http://")):
            link_text = title.replace("[", "\\[").replace("]", "\\]")
            job = "[%s](%s)" % (link_text, url.replace(" ", "%20").replace(")", "%29"))
        else:
            job = title
        lines.append(
            "| %s | %s | %s | %s | %s | %s |"
            % (
                _md(row.get("posted_at")),
                job,
                _md(row.get("company")),
                _md(row.get("location")),
                _md(row.get("salary_text")),
                _md(row.get("source_board")),
            )
        )
    if len(rows) > limit:
        lines.append("")
        lines.append("_Showing the first %d of %d rows._" % (limit, len(rows)))
    return "\n".join(lines) + "\n"
