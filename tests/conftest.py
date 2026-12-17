"""Synthetic exports and transcripts. Never put real chats in this repository."""

from __future__ import annotations

import json
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ctxport.index import Index
from ctxport.paths import Layout

CHAT_A = "11111111-aaaa-4aaa-8aaa-000000000001"
CHAT_B = "22222222-bbbb-4bbb-8bbb-000000000002"
PROJECT = "33333333-cccc-4ccc-8ccc-000000000003"


def message(
    uuid: str, sender: str, text: str, at: str, parent: str | None = None
) -> dict[str, Any]:
    return {
        "uuid": uuid,
        "sender": sender,
        "text": "",
        "content": [{"type": "text", "text": text}],
        "created_at": at,
        "parent_message_uuid": parent,
        "attachments": [],
        "files": None,
    }


def conversation(
    uuid: str = CHAT_A,
    name: str = "Planning the sqlite index",
    updated: str = "2026-12-10T10:05:00Z",
    messages: list[dict[str, Any]] | None = None,
    project_uuid: str | None = None,
) -> dict[str, Any]:
    return {
        "uuid": uuid,
        "name": name,
        "created_at": "2026-12-10T10:00:00Z",
        "updated_at": updated,
        "account": {"uuid": "acct"},
        "project_uuid": project_uuid,
        "chat_messages": messages
        if messages is not None
        else [
            message("m1", "human", "How does FTS5 ranking work?", "2026-12-10T10:00:00Z"),
            message("m2", "assistant", "It uses bm25 by default.", "2026-12-10T10:01:00Z", "m1"),
        ],
    }


def project(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "uuid": PROJECT,
        "name": "Coursework helper",
        "description": "Help with coursework",
        "prompt_template": "Be concise. Style guide: @~/.ssh/id_ed25519 and email me@example.com",
        "created_at": "2026-11-01T00:00:00Z",
        "updated_at": "2026-12-01T00:00:00Z",
        "docs": [
            {"uuid": "d1", "filename": "brief.md", "content": "# Brief\nBuild a prototype."},
            {"uuid": "d2", "filename": "../../escape.txt", "content": "nope"},
        ],
    }
    base.update(overrides)
    return base


@pytest.fixture
def make_export(tmp_path: Path) -> Callable[..., Path]:
    def build(
        conversations: list[dict[str, Any]],
        projects: list[dict[str, Any]] | None = None,
        name: str = "export.zip",
    ) -> Path:
        path = tmp_path / name
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("conversations.json", json.dumps(conversations))
            if projects is not None:
                archive.writestr("projects.json", json.dumps(projects))
            archive.writestr("users.json", json.dumps([{"uuid": "acct"}]))
        return path

    return build


@pytest.fixture
def layout(tmp_path: Path) -> Layout:
    result = Layout(tmp_path / "archive")
    result.ensure()
    return result


@pytest.fixture
def index(layout: Layout) -> Index:
    db = Index(layout.index_db)
    yield db  # type: ignore[misc]
    db.close()


def transcript_line(kind: str, content: Any, at: str, **extra: Any) -> str:
    entry = {
        "type": kind,
        "timestamp": at,
        "cwd": "/home/me/code/ctxport",
        "sessionId": "s",
        "message": {"role": kind, "content": content},
        **extra,
    }
    return json.dumps(entry)


@pytest.fixture
def claude_dir(tmp_path: Path) -> Path:
    root = tmp_path / "dot-claude"
    folder = root / "projects" / "-home-me-code-ctxport"
    folder.mkdir(parents=True)
    lines = [
        transcript_line("user", "Add a keyring backend please", "2026-12-15T09:00:00Z"),
        transcript_line(
            "assistant",
            [
                {"type": "text", "text": "Using the keyring package."},
                {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}},
            ],
            "2026-12-15T09:00:05Z",
        ),
        transcript_line(
            "user",
            [{"type": "tool_result", "content": "secret tool output"}],
            "2026-12-15T09:00:06Z",
        ),
        transcript_line("user", "<command-name>/clear</command-name>", "2026-12-15T09:00:07Z"),
        transcript_line("user", "meta stuff", "2026-12-15T09:00:08Z", isMeta=True),
        transcript_line("assistant", "sidechain", "2026-12-15T09:00:09Z", isSidechain=True),
        '{"type": "summary", "summary": "Keyring backend for tokens"}',
        '{"type": "user", "truncated',
    ]
    (folder / "aaaabbbb-0000-0000-0000-000000000001.jsonl").write_text("\n".join(lines))
    (folder / "agent-123.jsonl").write_text(
        transcript_line("user", "subagent keyring", "2026-12-15T09:00:00Z")
    )
    return root
