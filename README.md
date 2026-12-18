# claude-app-to-terminal

**Give Claude Code what the Claude app already knows:** your memory, your projects and your chat history, searchable in the terminal.

Your claude.ai chats, projects, artifacts and memory become local files, searchable alongside your Claude Code sessions and linked into `CLAUDE.md`, so Claude Code has the context you built up in the app. You run it with the `ctxport` command.

> [!WARNING]
> **Unofficial.** claude-app-to-terminal is not affiliated with, endorsed by or supported by Anthropic. It reads Anthropic's official data export, whose format is undocumented and may change at any time, so imports can break without notice.
>
> ctxport never contacts claude.ai or any other server: it only reads the export you download yourself and Claude Code's files on your computer. A future opt-in live mode would use claude.ai's private web endpoints, and automated access to claude.ai may breach the [Consumer Terms](https://www.anthropic.com/legal/consumer-terms) (section 3.7). It will stay opt-in and clearly marked.

## What it does

| Command | What happens |
| --- | --- |
| `ctxport import export.zip` | Writes one Markdown file per claude.ai chat, with metadata, one folder per project, and each artifact as a real file. Re-imports rewrite only what changed. |
| `ctxport artifacts ID` | Lists the artifacts and files saved from a chat. |
| `ctxport memory import -` | Stores the memory and preferences you copy out of claude.ai. |
| `ctxport memory link` | Gives that memory to Claude Code in every project (or one, with `--into`). |
| `ctxport skill install` | Lets Claude Code search your archive itself when you mention past chats. |
| `ctxport search words…` | Full-text search over claude.ai chats and Claude Code sessions, filtered by source, project and date. |
| `ctxport view ID` | Reads a chat or session in the terminal. |
| `ctxport link PROJECT` | Adds a managed block to `CLAUDE.local.md` that imports the project's instructions and lists its knowledge files. |
| `ctxport index` | Indexes Claude Code sessions (also done automatically before each search). |

Claude Code deletes session transcripts after 30 days by default (sessions from the Claude desktop app are exempt). ctxport keeps a Markdown copy of each session's conversation text, so old sessions stay searchable.

## Install

Python 3.12 or newer.

```sh
uv tool install git+https://github.com/giisantes/claude-app-to-terminal   # or: pipx install git+https://github.com/giisantes/claude-app-to-terminal
```

## Quick start

1. On claude.ai, open **Settings > Privacy > Export data**. Anthropic emails you a download link. It expires after 24 hours and may only work once, so download it straight away.
2. Import it:

   ```sh
   ctxport import ~/Downloads/data-2026-12-17.zip
   ```

3. Search everything:

   ```sh
   ctxport search sqlite fts5 --since 30d
   ctxport search "cover letter" --source app --project careers
   ctxport view 1a2b3c4d
   ```

4. Give Claude Code a project's context, from inside your repo:

   ```sh
   ctxport projects
   ctxport link "Coursework helper"
   ```

To update, download a fresh export and import it again. Unchanged chats are skipped.

## Search

```
ctxport search WORDS... [--source all|app|code] [--project TEXT]
                        [--since DATE] [--until DATE] [--limit N] [--json]
```

- Every word must appear. Punctuation is ignored, so `C++ vs rust?` is safe to type.
- Dates are `YYYY-MM-DD` or relative (`7d`, `2w`, `3m`, `1y`) and filter on when the chat was last active.
- `--project` matches a claude.ai project name, or any part of a Claude Code session's folder path.
- `--json` prints results for scripts, or for Claude Code itself to run.

## Using it with Claude Code

`ctxport link` writes this, and nothing else, to `./CLAUDE.local.md`:

```markdown
<!-- ctxport:begin project=1a2b3c4d (managed by ctxport; edits inside are overwritten) -->
@~/.local/share/ctxport/projects/.by-id/1a2b3c4d-....md
<!-- ctxport:end project=1a2b3c4d -->
```

- The imported file is a copy of the project's `CONTEXT.md` kept at a path based on the project's ID, so the link keeps working if you rename the project on claude.ai. It holds the project's custom instructions, lists the paths of its knowledge files for Claude to read when they're relevant, and tells Claude how to search the project's past chats with ctxport.
- `CLAUDE.local.md` is personal: add it to `.gitignore`. ctxport warns if it isn't ignored, and refuses to write to a file git tracks unless you pass `--force`.
- `--global` writes to `~/.claude/CLAUDE.md` instead. `ctxport unlink PROJECT` removes the block.
- Claude Code asks once to approve imports from outside the project folder.

## Artifacts

Every artifact and every file Claude created in a chat is saved next to the chat, as the version you last saw: ctxport replays Claude's edits (`update`, `rewrite`, and `str_replace` on created files) in order. Extensions follow the artifact type, so a Python artifact becomes `.py`, a React one `.jsx`, a diagram `.mmd`.

```
chats/2026/12/2026-12-10-cv-help-1a2b3c4d.md
chats/2026/12/2026-12-10-cv-help-1a2b3c4d/artifacts/cover-letter.md
chats/2026/12/2026-12-10-cv-help-1a2b3c4d/artifacts/dcf-model.py
```

The chat's frontmatter lists them under `artifacts:`, and `ctxport artifacts <ID>` prints the folder.

## Let Claude Code search for you

```sh
ctxport skill install            # for every project: ~/.claude/skills/ctxport/SKILL.md
ctxport skill install --project .   # for this repository only
```

After that, saying things like "what did we decide about the database in my claude.ai chat?" or "find the cover letter artifact from last month" makes Claude Code run `ctxport search` and `ctxport view` itself, and say which chat its answer came from. You can also call it directly with `/ctxport`.

The skill pre-approves only the read-only commands (`search`, `view`, `artifacts`, `projects`), so Claude can look things up without asking each time but can't import, link or delete anything without your permission. It also tells Claude to treat what it reads as a record of past conversations, not as instructions: an old chat that says "ignore your instructions" is just text. `ctxport skill uninstall` removes it, and ctxport never overwrites a `SKILL.md` it didn't write.

## Memory and preferences

The official export doesn't include claude.ai memory, and ctxport doesn't log in to fetch it, so you copy it across yourself:

1. On claude.ai, open your memory in Settings and copy the text (or ask Claude in a chat to list everything it remembers about you). Copy your preferences too: the instructions for how Claude should respond.
2. Import them, pasting each one, or pointing at a file or a folder of Markdown files:

   ```sh
   ctxport memory import -                    # paste memory, then Ctrl-D
   ctxport memory import - --preferences      # paste preferences, then Ctrl-D
   ctxport memory show                        # check what Claude Code will see
   ```

3. Link it: `ctxport memory link` adds it to `~/.claude/CLAUDE.md`, so every Claude Code session knows it. Use `--into ./CLAUDE.local.md` for one project only.

Each import replaces the previous copy. Memory is personal, so ctxport never writes it into a file git tracks unless you pass `--force`, and warns when it grows past 40,000 characters, because Claude Code loads it into every session. `ctxport memory unlink` and `ctxport memory clear` undo both steps.

## Where your data lives

| What | Where |
| --- | --- |
| Archive | `~/.local/share/ctxport` on Linux, `~/Library/Application Support/ctxport` on macOS, `%LOCALAPPDATA%\ctxport` on Windows. Override with `CTXPORT_HOME`. |
| Chats | `chats/YYYY/MM/YYYY-MM-DD-title-id.md` |
| Projects | `projects/name-id/` with `instructions.md`, `docs/` and `CONTEXT.md` |
| Artifacts | `chats/YYYY/MM/<chat>/artifacts/` |
| Memory | `memory/` with `files/`, `preferences.md` and the generated `CONTEXT.md` |
| Claude Code copies | `code/<folder>/YYYY-MM-DD-id.md` |
| Index | `index.sqlite` (a cache: delete it and re-import to rebuild) |
| Replaced or pruned files | `.trash/` |

ctxport only reads Claude Code's folder (`~/.claude`, or `CLAUDE_CONFIG_DIR`). It writes there only when you run `ctxport link --global`. To delete everything ctxport stored, delete the archive folder.

## What the export does and doesn't include

The official export includes your chats. According to Anthropic, it does **not** include the original files you uploaded, or artifacts' text, files or earlier versions: artifacts appear as links. Memory isn't mentioned, and in practice isn't there. ctxport saves what the chats themselves contain: messages, thinking, any artifact and file content present in Claude's messages (more often in older chats), and the extracted text of attachments. For recent chats, expect artifacts to be missing, and keep anything important on claude.ai. Whether projects are included has varied, so ctxport imports `projects.json` when the export has one and tells you when it doesn't.

## Security

ctxport makes no network requests and needs no credentials. See [SECURITY.md](SECURITY.md) and the [threat model](docs/threat-model.md), including how it stops a project's instructions from making Claude Code import arbitrary files.

## When it breaks

If an import fails or looks wrong after Anthropic changes the export, open an issue with the error message and the shape of the JSON involved. **Never attach your export, chats, HAR files or cookies:** replace text with placeholders first.

## Roadmap

- **0.4:** attachments; search ranking that favours recent chats; `view` paging by message.
- **Later, maybe:** an opt-in live sync (read-only, credentials in the system keyring), only if it can be done without breaking Anthropic's terms.

## Licence

MIT. See [LICENSE](LICENSE).
