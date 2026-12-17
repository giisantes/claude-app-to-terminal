# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - Unreleased

### Added

- `import`: Anthropic's official data export (zip, folder or `conversations.json`) to one Markdown file per chat, incremental by content hash. Keeps the branch the user last saw; renders thinking, artifacts, created files and attachment text.
- Projects from `projects.json`: instructions, knowledge files and a generated `CONTEXT.md`.
- `index`: Claude Code session transcripts indexed read-only, with Markdown copies that outlive Claude Code's cleanup.
- `search`: SQLite FTS5 search across both sources, filtered by source, project and date, with `--json` output.
- `view`: chats and sessions rendered in the terminal.
- `link` / `unlink`: managed import blocks in `CLAUDE.local.md` or `~/.claude/CLAUDE.md`.
- Security: import-injection neutralising, safe file names, no archive extraction, private data folder.
