# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [0.3.1] - Unreleased

### Changed

- The project is now called claude-app-to-terminal on GitHub and PyPI. The command is still `ctxport`.

### Security

- `link` ran read-only git queries that a repository's own `.git/config` could hijack (`core.fsmonitor`) to run any command, for example in a repo unpacked from an untrusted archive. Git is now called with `core.fsmonitor` and hooks disabled, with a regression test.

### Fixed

- Renaming a project on claude.ai no longer breaks its link: `link` now imports a copy of `CONTEXT.md` at a path based on the project's ID, and marks the block with the ID. Blocks written by 0.3.0 use the old key: run `ctxport unlink` and `ctxport link` once.
- Search snippets no longer show `<details>` tags and code-fence markers.
- `import` on a folder looks only in that folder and one level down, instead of scanning everything beneath it.
- The README now says what the official export leaves out, according to Anthropic: uploaded files, and artifacts' text, files and versions.
- A link test assumed POSIX paths and would have failed on Windows CI.
- The pre-commit ruff version matches the locked one, so local formatting and CI agree.

## [0.3.0] - 2026-12-17

### Added

- `ctxport skill install | uninstall`: a Claude Code skill, so Claude searches your claude.ai chats, projects, artifacts and past sessions itself when you mention them. It pre-approves only the read-only commands (`search`, `view`, `artifacts`, `projects`) and tells Claude to treat retrieved text as data, not instructions. It never overwrites a `SKILL.md` it did not write.
- `status` shows whether the skill is installed.
- Release workflow: a version tag runs the tests, publishes to PyPI with trusted publishing (no stored token) and creates the GitHub release from this changelog.

## [0.2.0] - 2026-12-17

### Added

- Artifacts and files Claude created are saved next to each chat as real files, at their final version: artifact `update`/`rewrite` and file `str_replace` edits are replayed in order. Extensions follow the artifact type and language. Listed in the chat's frontmatter and by `ctxport artifacts <ID>`.
- `ctxport memory import | show | link | unlink | clear`: memory and preferences copied out of claude.ai, written to a `CONTEXT.md` that is linked into `~/.claude/CLAUDE.md` or one project's `CLAUDE.local.md`.
- `status` reports stored memory.

### Security

- Memory folders are read without following symlinks, file by file with a 1 MiB cap, and `@` imports in memory text are neutralised like project instructions.

## [0.1.0] - 2026-12-17

### Added

- `import`: Anthropic's official data export (zip, folder or `conversations.json`) to one Markdown file per chat, incremental by content hash. Keeps the branch the user last saw; renders thinking, artifacts, created files and attachment text.
- Projects from `projects.json`: instructions, knowledge files and a generated `CONTEXT.md`.
- `index`: Claude Code session transcripts indexed read-only, with Markdown copies that outlive Claude Code's cleanup.
- `search`: SQLite FTS5 search across both sources, filtered by source, project and date, with `--json` output.
- `view`: chats and sessions rendered in the terminal.
- `link` / `unlink`: managed import blocks in `CLAUDE.local.md` or `~/.claude/CLAUDE.md`.
- Security: import-injection neutralising, safe file names, no archive extraction, private data folder.
