# Roadmap — Pareto EasyMount Kit for Rclone

Phases in dependency order. The state file (project.yaml) is what is
actually next; this doc is the plan those steps promote from.

**Current phase: Phase 0 → 1.**

## Versioning (ADR-004)

- **v1 — personal, minimal UX.** Phases 0–3 core functionality for a
  technical user (the owner): hand-edited settings, Terminal-run
  scripts, target = running on the owner's own MacBook within days.
  Phase 4 is NOT in v1. SyncTray does not guide v1 design.
- **v2 — family UX.** Phase 4 (guided installer, plain-language
  everything) and any SyncTray-informed design live here.

## Phase 0 — Foundations
Repo + project state, the settings-file schema (the one file a user
edits), and the guided rclone setup: install rclone, create the
user's own Google OAuth client ID, and **publish the OAuth app** (an
app left in Testing mode gets its refresh tokens expired by Google
after 7 days). Exit: a fresh machine can go from nothing to an
authenticated `rclone lsd` against one account using only the
installer script.

## Phase 1 — Mount layer (browse everything)
nfsmount manager: one mount per configured remote, launchd agents to
start on login and restart on failure, VFS cache in `full` mode with
size/age policy from settings. Exit: all of a test user's accounts
visible in Finder, files open on demand, cache evicts by policy.

## Phase 2 — Offline layer (bisync, safely) — PARKED (ADR-005, 2026-11-04)

Parked, not cancelled: the kit is mount-only kit-wide until
real-use evidence says otherwise. Revival rule and rationale in
ADR-005 / design.md D7. The text below is the plan *if revived*,
unchanged.

Bisync runner for user-designated offline folders, with the full
safety stack from ADR-002 wired in and assembled from settings:
`--check-access`, `--recover`, `--resilient`, `--max-delete`,
`--conflict-resolve newer` with loser preservation, per-side
backup-dirs. Exit: a test folder survives the Phase 5 failure drills
in miniature (both-sides edit, offline edit, interrupted run).

## Phase 3 — Self-healing & hygiene
While Phase 2 is parked (ADR-005), this phase is mount-only: the
doctor checks mount/cache health and renders the plain-language
status view below; the bisync self-healing and purge duties in
this paragraph apply only if Phase 2 is revived.
The doctor: detects lockout / missing-baseline / stale-listing
states, performs a guarded auto-resync (dry-run first; abort +
notify if the dry run would delete above the threshold), and
notifies in plain language. Purge jobs: sync-trash and conflict-loser
copies older than the retention window are deleted on schedule.
Status view: one command that says, per folder, "healthy / healed /
needs a human," in words a family member can act on.

## Phase 4 — Installer & family UX (v2 — deferred per ADR-004)
Guided install: prompts for accounts, walks the OAuth steps in the
browser, generates the settings file with sane defaults, installs
the launchd agents, runs a first sync in dry-run for review.
Exit: a non-technical tester completes an install on a clean user
account without touching a config file by hand.

## Phase 5 — Upstream decision & hardening
Execute the fork-vs-build decision (dec-1) using the codebase
evaluation in design.md (rclone-bisync-launchd-macos, SyncTray).
Failure-injection suite against disposable cloud folders (the
bisync drills apply only if Phase 2 is revived, ADR-005): kill
mid-sync, delete baseline listings, unmount the target drive, fill
the disk, rename a large folder (the max-delete/track-renames
papercut), go offline mid-edit on both sides. Nothing ships to
family before this suite passes.

## Phase 6 — Server companion (optional)
The same settings format drives one-way backup jobs on a home
server (cloud accounts → local storage, backup-dir versioning,
scheduled with the same doctor reporting). Reuses everything; no
new concepts for the user.

## Dependency notes
- Phase 2 depends on the settings schema (Phase 0) — every safety
  flag is assembled from it, never hard-coded.
- Phase 3's doctor depends on Phase 2's exit codes and log layout.
- Phase 4 cannot start until Phases 1–3 work by hand; automating a
  broken manual process just hides the breakage.
- Personal data migrations are NOT a phase. They happen per-install,
  outside this project.
