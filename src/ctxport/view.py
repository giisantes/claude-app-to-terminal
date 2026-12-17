"""Render an archived chat or session nicely in the terminal."""

from __future__ import annotations

import json
import re

from rich.console import Console, Group
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

# C0 controls (except tab and newline), DEL and C1 controls: an escape sequence
# hidden in chat text must not reach the terminal and rewrite what it shows.
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
SUMMARY = re.compile(r"<details>\s*<summary>(.*?)</summary>", re.S)
HEADING = re.compile(r"^## (You|Claude) · (.+)$", re.M)


def strip_controls(text: str) -> str:
    return CONTROL.sub("", text)


def split_frontmatter(markdown: str) -> tuple[dict[str, object], str]:
    if not markdown.startswith("---\n"):
        return {}, markdown
    head, _, body = markdown[4:].partition("\n---\n")
    fields: dict[str, object] = {}
    for line in head.splitlines():
        key, sep, value = line.partition(": ")
        if not sep:
            continue
        try:
            fields[key] = json.loads(value)
        except json.JSONDecodeError:
            fields[key] = value
    return fields, body


def _terminal_markdown(body: str) -> str:
    """Rich does not render HTML: turn collapsible blocks into labelled quotes."""
    body = SUMMARY.sub(lambda m: f"**▸ {m.group(1).strip()}**", body)
    return body.replace("</details>", "")


def render(markdown: str) -> Group:
    fields, body = split_frontmatter(strip_controls(markdown))
    meta = Table.grid(padding=(0, 2))
    meta.add_column(style="dim")
    meta.add_column()
    for key in ("source", "project", "created", "updated", "messages", "turns", "url", "resume"):
        if fields.get(key) not in (None, ""):
            meta.add_row(key, str(fields[key]))
    title = str(fields.get("title", ""))
    body = re.sub(r"^# .*\n", "", body.lstrip(), count=1)

    parts: list[object] = [Panel(meta, title=Text(title, style="bold"), expand=False)]
    chunks = HEADING.split(body)
    if chunks[0].strip():
        parts.append(Markdown(_terminal_markdown(chunks[0])))
    for who, when, text in zip(chunks[1::3], chunks[2::3], chunks[3::3], strict=False):
        style = "bold cyan" if who == "You" else "bold magenta"
        parts.append(Rule(Text(f"{who} · {when}", style=style), align="left"))
        parts.append(Markdown(_terminal_markdown(text.strip()), code_theme="ansi_dark"))
    return Group(*parts)  # type: ignore[arg-type]


def show(markdown: str, console: Console, pager: bool) -> None:
    content = render(markdown)
    if pager:
        with console.pager(styles=True):
            console.print(content)
    else:
        console.print(content)
