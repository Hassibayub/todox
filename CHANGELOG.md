# Changelog

All notable changes to this project are recorded here. Versions follow [semantic versioning](https://semver.org/).

The distribution is named `todox-tui` (the PyPI name `todox` belongs to an unrelated project); the import package is `todox` and the command is `todo`.

## Unreleased

- Fix: TickTick sync no longer stops when a list has 200 or more tasks completed in one year.
- Redesigned the interface around the terminal's own colors and any screen size. Projects show one line each with todo / doing / review / done columns, and a progress meter on wide terminals. Open tasks are grouped under a heading per project with each task's section on the right. Status marks are colored (yellow in progress, cyan in review, green done) using only named ANSI colors, so the terminal theme decides how they look.
- New and edited tasks are typed in place, in the row where they will be saved, with line-editing keys; the footer names the destination file.
- The header shows a breadcrumb, view state (`done hidden`, `dates`, `/search`) and sync status. Footer hints drop lowest priority first and keep `? keys`; messages sit beside the hints and clear on the next key.
- Layout tiers from under 40 to 150+ columns: tiny panes clip rows and count what is below; terminals 150+ columns wide show a projects pane beside the task list (`Tab` switches). The keys screen splits into four groups and fades keys that do not apply.
- Fix: resizing the terminal now lays out at the new size instead of the previous one.

- Add and update tasks from global mode: on the Open tasks list, `n` adds to the selected task's project and section, `e` edits, and `Space`/`1–4` change status; on Projects, `n` adds to the selected project's Main section. The prompt names the project the task is saved to.

- Up/Down arrows now move the selection through the same code path as `j`/`k`, so they keep working when the list itself is not focused; they no longer fall back to being a no-op while `j`/`k` work. Arrows in the search/add/edit prompt still move the text cursor.

- Keep the cursor responsive on large files: moving the selection repaints only the row losing the `>` marker and the row gaining it instead of every row, and refreshing, toggling dates or changing a status reuses the existing rows instead of rebuilding the whole list. A refresh or terminal resize no longer blocks the event loop for seconds.

- Open local tasks immediately and sync in an owned background process. Quit stops and reaps it promptly instead of waiting for a network thread; interrupted uploads retain their journal records. View changes and display workers no longer cancel sync.
- Short, plain-language sync output by default; hide normal skips and internal paths, summarize optional cleanup once, show actual changes and actionable review items. `--verbose` retains the detailed report; JSON output stays compatible.
- Keep conflict-resolution failures visible and run resolution in the background, without blocking keyboard navigation or quitting.
- Delete tasks and remove sections with `x`/`Backspace` then a single `y`; no need to type DELETE. Any other key cancels and keeps its normal meaning.

- Audit fixes: preserve edits made during upload, reject stale local/remote writes and retirement, retain remote-only metadata, handle mixed-case tags consistently, and keep failed TUI resolutions visible. Read-only previews cannot execute conflict resolution; uncertain server errors cannot blindly repeat creation.

- SQLite-backed project registry and sync mappings, with read-only legacy JSON fallback, atomic migration, private snapshots and consistent database backups. Markdown remains the editable local task source.
- Durable sync-run/operation history, recoverable interrupted imports, unknown-upload retry protection, field-level baseline snapshots and safe independent text/status merging.
- Sync project tags across Inbox and all accessible TickTick lists, retain actual remote list ids, and pause removed or ambiguous project tags. Capped discovery stops rather than implying deletion.
- Local status/history/recovery/doctor commands, JSON export, and per-project local-only/sync controls.

- Active-only first uploads: completed local history stays local. Approved completed-copy cleanup retains local-only sync records, and reopened tasks restore their remote copy.
- First launch previews rather than writing after the active-only upgrade; the first manual sync backs up local files and state. Custom registries require explicit auto-sync opt-in.
- Read-only previews no longer create lists. JSON output includes per-project counts and remote ids; `--cleanup-temp` previews tracked temporary-workspace pollution without deleting untracked tasks.
- Preserve personal tags, block duplicate ids and ambiguous project tags, pause duplicate-title imports, protect unreadable files, checkpoint writes, and reject overlapping/stale writers.
- Isolate test credentials, registry, and state, and block real network access in tests.

- `Esc` now dismisses the status line (`Dates visible`, `Task copied`, `Sync failed · …`), so the key hints come back. On a local project screen `Esc` had nothing else to do and a status message stayed on screen until another action replaced it.
- Rows use the full terminal width instead of a centered 100-cell column, and a wrapped row's continuation lines line up under its own text instead of starting at the left edge. The wrap is structural: the checkbox is its own column and the text wraps beside it.
- `w` switches long rows between wrapping and one-line clipping, ending in `…`; `TODOX_WRAP=0` starts clipped. Section titles and the global task list follow the same setting.

## 0.4.4

- Sync with TickTick once when the app starts, staying silent when nothing changed and never opening the conflict screen from a launch sync. `Y` still syncs on demand; `TODOX_AUTO_SYNC=0` starts quietly.

## 0.4.3

- Read completed TickTick tasks during sync. TickTick's project endpoint returns open tasks only, which made every completed task look deleted and produced false conflicts; the completed view is now merged in, with per-year windows as a fallback past the 200-task cap.

## 0.4.2

- `y` copies the selected task (or section name, or project path); TickTick sync moved to `Y`.

## 0.4.1

- Draw with the terminal's own palette: the app now uses the ANSI theme, leaves the terminal background untouched, marks the selected row with `>` and bold instead of a filled bar, and dims secondary text. `TODOX_THEME` overrides the theme.

## 0.4.0

- Optional two-way TickTick sync: a dedicated `TODO.md` list, project names as tags, hidden inline task ids, conflicts paused instead of overwritten, deletions opt-in.
- Rewrote the app in Python with [Textual](https://textual.textualize.io/): responsive Projects, global Tasks and per-project views, a hidden Main section, completed/date toggles, and completion dates written to `TODO.md`.
- Local `TODO.md` files keep their line endings and unrelated Markdown, guarded by a cooperative lock, a stale-file check, and atomic replacement.

## 0.2.0

- Last release of the hand-written ANSI version built with Bun and TypeScript.
