"""Command line interface."""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.table import Table

from ctxport import __version__, memory, skill
from ctxport.claude_code import index_sessions
from ctxport.export import ExportError, read_export
from ctxport.index import MARK_OFF, MARK_ON, Index, LookupFailed, ProjectRow, Source
from ctxport.link import LinkRefused, add_block, linked_keys, remove_block
from ctxport.paths import Layout, claude_config_dir, default_layout
from ctxport.store import artifacts_dir, import_export, stable_context
from ctxport.view import show, strip_controls

app = typer.Typer(
    help="Your claude.ai chats and projects as local Markdown, searchable alongside your "
    "Claude Code sessions. Unofficial: not affiliated with Anthropic.",
    no_args_is_help=True,
    add_completion=False,
)
# soft_wrap: never break lines ourselves, so paths stay whole when output is piped
# to another program (Claude Code reads it that way).
out = Console(soft_wrap=True)
err = Console(stderr=True, soft_wrap=True)

RELATIVE = re.compile(r"^(\d+)([dwmy])$")


class SourceChoice(StrEnum):
    all = "all"
    app = "app"
    code = "code"


_opened: list[Index] = []


def _open() -> tuple[Layout, Index]:
    layout = default_layout()
    layout.ensure()
    index = Index(layout.index_db)
    _opened.append(index)
    return layout, index


def _close_all() -> None:
    while _opened:
        _opened.pop().close()


def parse_date(value: str | None, *, end: bool = False) -> datetime | None:
    """`2026-12-01`, or relative: `7d`, `2w`, `3m`, `1y`. An end date includes its day."""
    if not value:
        return None
    relative = RELATIVE.match(value.strip().lower())
    if relative:
        amount, unit = int(relative[1]), relative[2]
        days = amount * {"d": 1, "w": 7, "m": 30, "y": 365}[unit]
        return datetime.now(UTC) - timedelta(days=days)
    try:
        day = datetime.strptime(value.strip(), "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError as exc:
        raise typer.BadParameter("Use YYYY-MM-DD, or 7d / 2w / 3m / 1y.") from exc
    return day + timedelta(days=1) if end else day


def find_project(index: Index, query: str) -> ProjectRow:
    projects = index.projects()
    needle = query.strip().lower()
    exact = [p for p in projects if needle in (p.uuid.lower(), p.slug, p.name.lower())]
    matches = exact or [
        p for p in projects if needle in p.name.lower() or p.uuid.lower().startswith(needle)
    ]
    if not matches:
        raise LookupFailed(f"No project matches {query!r}. See `ctxport projects`.")
    if len(matches) > 1:
        names = ", ".join(p.name for p in matches[:6])
        raise LookupFailed(f"{query!r} matches several projects: {names}")
    return matches[0]


def project_key(row: ProjectRow) -> str:
    """Block marker key: the project ID, so a rename doesn't orphan the block."""
    return f"project={row.uuid[:8]}"


def link_target(into: Path | None, global_: bool) -> Path:
    if into and global_:
        raise typer.BadParameter("Use either --into or --global, not both.")
    if global_:
        return claude_config_dir() / "CLAUDE.md"
    return (into or Path("CLAUDE.local.md")).expanduser().resolve()


@app.command("import")
def import_cmd(
    export: Annotated[
        Path, typer.Argument(help="The export .zip, its folder, or conversations.json.")
    ],
    prune: Annotated[
        bool, typer.Option(help="Move chats missing from this export to the trash folder.")
    ] = False,
) -> None:
    """Import Anthropic's official data export (Settings > Privacy > Export data)."""
    layout, index = _open()
    data = read_export(export)
    with out.status("Writing Markdown and updating the index…"):
        report = import_export(layout, index, data, prune=prune)
    out.print(
        f"Chats: [green]{report.chats_new} new[/], [yellow]{report.chats_updated} updated[/], "
        f"{report.chats_unchanged} unchanged."
    )
    if report.artifacts_written:
        out.print(f"Artifacts and files saved: {report.artifacts_written}.")
    if report.has_projects_file:
        out.print(
            f"Projects: [green]{report.projects_new} new[/], "
            f"[yellow]{report.projects_updated} updated[/], {report.projects_unchanged} unchanged."
        )
    else:
        out.print("[dim]This export has no projects.json, so no projects were imported.[/]")
    if report.chats_trashed:
        out.print(f"Moved {report.chats_trashed} chats missing from this export to the trash.")
    elif report.chats_missing:
        out.print(
            f"[dim]{len(report.chats_missing)} archived chats are not in this export. "
            "They were kept; use --prune to move them to the trash.[/]"
        )
    for problem in report.skipped:
        err.print(f"[yellow]Skipped[/] {problem}")
    out.print(f"[dim]Archive: {layout.root}[/]")


@app.command("index")
def index_cmd(
    claude_dir: Annotated[
        Path | None, typer.Option(help="Claude Code's config folder. Default: ~/.claude.")
    ] = None,
) -> None:
    """Index local Claude Code sessions (only changed transcripts are re-read)."""
    layout, index = _open()
    report = index_sessions(layout, index, claude_dir or claude_config_dir())
    out.print(
        f"Claude Code sessions: [green]{report.new} new[/], [yellow]{report.updated} updated[/], "
        f"{report.unchanged} unchanged."
    )


@app.command()
def search(
    words: Annotated[list[str], typer.Argument(help="Words that must all appear.")],
    source: Annotated[SourceChoice, typer.Option(help="app = claude.ai, code = Claude Code.")] = (
        SourceChoice.all
    ),
    project: Annotated[
        str | None, typer.Option(help="Project name or folder path contains this.")
    ] = None,
    since: Annotated[str | None, typer.Option(help="Last active on or after: date or 7d.")] = None,
    until: Annotated[str | None, typer.Option(help="Last active on or before this date.")] = None,
    limit: Annotated[int, typer.Option(min=1, max=500)] = 20,
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    refresh: Annotated[
        bool, typer.Option(help="Re-index changed Claude Code sessions first.")
    ] = True,
) -> None:
    """Full-text search across claude.ai chats and Claude Code sessions."""
    layout, index = _open()
    if refresh and source is not SourceChoice.app:
        index_sessions(layout, index, claude_config_dir())
    chosen: Source | None = None
    if source is SourceChoice.app:
        chosen = "app"
    elif source is SourceChoice.code:
        chosen = "code"
    hits = index.search(
        " ".join(words),
        source=chosen,
        project=project,
        since=parse_date(since),
        until=parse_date(until, end=True),
        limit=limit,
    )
    if as_json:
        rows = [
            {
                "id": hit.document.ext_id,
                "source": hit.document.source,
                "title": hit.document.title,
                "project": hit.document.project,
                "created": hit.document.created,
                "updated": hit.document.updated,
                "path": hit.document.path,
                "snippet": hit.snippet.replace(MARK_ON, "").replace(MARK_OFF, ""),
            }
            for hit in hits
        ]
        sys.stdout.write(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
        return
    if not hits:
        out.print("No matches.")
        return
    table = Table(show_lines=True, expand=True)
    table.add_column("ID", style="bold", no_wrap=True)
    table.add_column("When", no_wrap=True)
    table.add_column("Where", no_wrap=True)
    table.add_column("Title and match", ratio=1)
    for hit in hits:
        doc = hit.document
        where = "claude.ai" if doc.source == "app" else "Claude Code"
        project_name = Path(doc.project).name if doc.source == "code" else doc.project
        if project_name:
            where += f"\n[dim]{project_name}[/]"
        snippet = (
            escape(strip_controls(hit.snippet))
            .replace(MARK_ON, "[bold yellow]")
            .replace(MARK_OFF, "[/]")
        )
        table.add_row(
            doc.ext_id[:8],
            doc.updated[:10],
            where,
            f"[bold]{escape(strip_controls(doc.title))}[/]\n{snippet}",
        )
    out.print(table)
    out.print("[dim]Open one with `ctxport view <ID>`.[/]")


@app.command()
def view(
    ident: Annotated[str, typer.Argument(metavar="ID", help="A chat or session ID, or its start.")],
    raw: Annotated[bool, typer.Option(help="Print the Markdown file as it is.")] = False,
    pager: Annotated[bool, typer.Option(help="Page long output.")] = True,
) -> None:
    """Show one chat or Claude Code session."""
    _, index = _open()
    document = index.find(ident)
    markdown = Path(document.path).read_text(encoding="utf-8")
    if not sys.stdout.isatty():
        sys.stdout.write(markdown)  # Piped to a file or another program: exact bytes.
        return
    if raw:
        sys.stdout.write(strip_controls(markdown))
        return
    show(markdown, out, pager=pager)


@app.command()
def artifacts(
    ident: Annotated[str, typer.Argument(metavar="ID", help="A claude.ai chat ID, or its start.")],
) -> None:
    """List the artifacts and files saved from one claude.ai chat."""
    _, index = _open()
    document = index.find(ident)
    if document.source != "app":
        raise LookupFailed("Artifacts are saved for claude.ai chats only.")
    folder = artifacts_dir(Path(document.path))
    files = sorted(folder.iterdir()) if folder.is_dir() else []
    if not files:
        out.print(f"No artifacts in [bold]{escape(document.title)}[/].")
        return
    out.print(f"[bold]{escape(document.title)}[/] · {len(files)} saved:")
    for path in files:
        out.print(f"{escape(str(path))}  [dim]({path.stat().st_size:,} bytes)[/]")


@app.command()
def projects() -> None:
    """List imported claude.ai projects."""
    _, index = _open()
    rows = index.projects()
    if not rows:
        out.print("No projects yet. Run `ctxport import <export.zip>`.")
        return
    table = Table()
    table.add_column("Project", style="bold")
    table.add_column("Folder")
    for row in rows:
        table.add_row(row.name, row.path)
    out.print(table)


@app.command()
def link(
    project: Annotated[str, typer.Argument(help="Project name, folder name or ID.")],
    into: Annotated[
        Path | None, typer.Option(help="File to add the import to. Default: ./CLAUDE.local.md")
    ] = None,
    global_: Annotated[
        bool, typer.Option("--global", help="Add it to ~/.claude/CLAUDE.md instead.")
    ] = False,
    force: Annotated[bool, typer.Option(help="Allow a file that git tracks.")] = False,
) -> None:
    """Point Claude Code at a project's instructions and knowledge files."""
    _, index = _open()
    row = find_project(index, project)
    target = link_target(into, global_)
    layout = default_layout()
    result = add_block(target, project_key(row), stable_context(layout, row.uuid), force=force)
    for warning in result.warnings:
        err.print(f"[yellow]Warning:[/] {warning}")
    verb = "Linked" if result.changed else "Already linked"
    out.print(f"{verb} [bold]{row.name}[/] in {result.target}")
    if result.changed:
        out.print(
            "[dim]Claude Code asks once to approve imports from outside the project folder.[/]"
        )


@app.command()
def unlink(
    project: Annotated[str, typer.Argument(help="Project name, folder name or ID.")],
    into: Annotated[Path | None, typer.Option(help="Default: ./CLAUDE.local.md")] = None,
    global_: Annotated[bool, typer.Option("--global")] = False,
) -> None:
    """Remove a project's managed block. Nothing else in the file changes."""
    _, index = _open()
    row = find_project(index, project)
    target = link_target(into, global_)
    if remove_block(target, project_key(row)):
        out.print(f"Removed {row.name} from {target}")
    else:
        left = ", ".join(linked_keys(target)) or "none"
        out.print(f"{row.name} was not linked in {target} (linked: {left}).")


memory_app = typer.Typer(
    help="claude.ai memory and preferences, copied in by you, for Claude Code.",
    no_args_is_help=True,
)
app.add_typer(memory_app, name="memory")

MEMORY_KEY = "memory"


def _source(path: str) -> tuple[Path | None, str | None]:
    """`-` reads pasted text from standard input."""
    if path == "-":
        if sys.stdin.isatty():
            err.print("Paste the text, then press Ctrl-D (Ctrl-Z then Enter on Windows).")
        return None, sys.stdin.read()
    return Path(path).expanduser(), None


@memory_app.command("import")
def memory_import(
    source: Annotated[
        str, typer.Argument(help="A text or Markdown file, a folder of them, or - to paste.")
    ],
    preferences: Annotated[
        bool, typer.Option(help="This is your preferences text, not your memory.")
    ] = False,
) -> None:
    """Store memory (or preferences) copied from claude.ai, replacing the last copy."""
    layout = default_layout()
    path, text = _source(source)
    if preferences:
        memory.import_preferences(layout, path, text)
        out.print("Preferences saved.")
    else:
        count = memory.import_memory(layout, path, text)
        out.print(f"Memory saved: {count} file{'s' if count != 1 else ''}.")
    context = memory.context_file(layout)
    if memory.is_large(context):
        err.print(
            "[yellow]Warning:[/] this is over 40,000 characters. Claude Code loads it in every "
            "session it is linked to, which uses up context."
        )
    out.print(f"[dim]{context}. Run `ctxport memory link` to give it to Claude Code.[/]")


@memory_app.command("show")
def memory_show() -> None:
    """Print what Claude Code would see."""
    current = memory.state(default_layout())
    if current.context is None:
        out.print("No memory yet. Copy it from claude.ai and run `ctxport memory import -`.")
        return
    text = current.context.read_text(encoding="utf-8")
    if sys.stdout.isatty():
        out.print(Markdown(strip_controls(text)))
    else:
        sys.stdout.write(text)


@memory_app.command("link")
def memory_link(
    into: Annotated[
        Path | None, typer.Option(help="A project's CLAUDE.local.md instead of the global file.")
    ] = None,
    force: Annotated[bool, typer.Option(help="Allow a file that git tracks.")] = False,
) -> None:
    """Import your memory in ~/.claude/CLAUDE.md (every project), or one project with --into."""
    current = memory.state(default_layout())
    if current.context is None:
        raise LookupFailed("No memory yet: run `ctxport memory import` first.")
    target = link_target(into, global_=into is None)
    result = add_block(target, MEMORY_KEY, current.context, force=force)
    for warning in result.warnings:
        err.print(f"[yellow]Warning:[/] {warning}")
    out.print(f"{'Linked' if result.changed else 'Already linked'} memory in {result.target}")


@memory_app.command("unlink")
def memory_unlink(
    into: Annotated[Path | None, typer.Option(help="Default: ~/.claude/CLAUDE.md")] = None,
) -> None:
    """Remove the memory block. Nothing else in the file changes."""
    target = link_target(into, global_=into is None)
    removed = remove_block(target, MEMORY_KEY)
    out.print(f"Removed memory from {target}" if removed else f"Memory was not linked in {target}.")


@memory_app.command("clear")
def memory_clear() -> None:
    """Move stored memory and preferences to the trash."""
    if memory.clear(default_layout()):
        out.print("Memory moved to the trash. Run `ctxport memory unlink` to remove the import.")
    else:
        out.print("No memory stored.")


skill_app = typer.Typer(
    help="A Claude Code skill so Claude can search your history itself.",
    no_args_is_help=True,
)
app.add_typer(skill_app, name="skill")


def _skills_root(project: Path | None) -> Path:
    if project is not None:
        return project.expanduser().resolve() / ".claude" / "skills"
    return claude_config_dir() / "skills"


@skill_app.command("install")
def skill_install(
    project: Annotated[
        Path | None,
        typer.Option(help="Install into this project folder instead of for all projects."),
    ] = None,
    force: Annotated[bool, typer.Option(help="Replace a SKILL.md ctxport did not write.")] = False,
) -> None:
    """Install the skill: Claude Code then searches your archive when you mention past chats."""
    result = skill.install(_skills_root(project), force=force)
    verb = "Installed" if result.changed else "Already up to date:"
    out.print(f"{verb} {result.path}")
    if result.changed:
        out.print(
            "[dim]Start a new Claude Code session to pick it up, or type /ctxport to use it.[/]"
        )


@skill_app.command("uninstall")
def skill_uninstall(
    project: Annotated[
        Path | None, typer.Option(help="The project folder it was installed in.")
    ] = None,
) -> None:
    """Remove the skill."""
    root = _skills_root(project)
    if skill.uninstall(root):
        out.print(f"Removed {skill.skill_path(root)}")
    else:
        out.print("The skill was not installed there.")


@app.command()
def status() -> None:
    """Where the archive is and what it holds."""
    layout, index = _open()
    counts = index.counts()
    out.print(f"Archive:              {layout.root}")
    out.print(f"claude.ai chats:      {counts.get('app', 0)}")
    out.print(f"claude.ai projects:   {len(index.projects())}")
    out.print(f"Claude Code sessions: {counts.get('code', 0)} (from {claude_config_dir()})")
    installed = skill.skill_path(claude_config_dir() / "skills").exists()
    skill_state = "installed" if installed else "not installed (ctxport skill install)"
    out.print(f"Claude Code skill:    {skill_state}")
    current = memory.state(layout)
    if current.context:
        count = len(current.files)
        parts = [f"{count} memory file{'s' if count != 1 else ''}"]
        if current.preferences:
            parts.append("preferences")
        out.print(f"Memory:               {', '.join(parts)}, copied {current.imported_at}")
    else:
        out.print("Memory:               none")


def _version(value: bool) -> None:
    if value:
        out.print(f"ctxport {__version__}")
        raise typer.Exit


@app.callback()
def _root(
    ctx: typer.Context,
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show version.")
    ] = False,
) -> None:
    """Unofficial. Uses only Anthropic's official data export and your local files."""
    ctx.call_on_close(_close_all)


def main() -> None:
    try:
        app()
    except (
        ExportError,
        LookupFailed,
        LinkRefused,
        memory.MemoryImportError,
        skill.SkillRefused,
    ) as exc:
        err.print(f"[red]Error:[/] {exc}")
        raise SystemExit(1) from None
