<!--
ROLE: orientation — this document is the project's Compass.
RULES: exactly ONE compass per project. This doc points; it does not
repeat. Decisions live in the ADR records; decisions WAITING live in
project.yaml's queue — neither is duplicated here.
-->

# Pareto EasyMount Kit for Rclone — the Compass

## Mission / north star

Build an open, replicable replacement for odrive on top of rclone:
one tool that puts *all* of a person's cloud drives — many Google
Drive accounts, OneDrive, and anything else rclone speaks — on one
Mac, with odrive's signature behavior (download-on-open with
age-based eviction — the cache doubles as the offline story;
there are no guaranteed-offline folders, the bisync layer being
parked per ADR-005) and a
safety model strong enough to hand to a non-technical family member.
Success = an install a family member can run from a script and a
settings file, that never silently deletes anything, and that the
owner can re-create from this repo alone.

## Current shape

Planning + scaffold (2026-11-02). The research and product decisions
are done (see ADRs); the code is a skeleton: settings template and
wrapper-script stubs that encode the safety spec. No working sync
yet. Scope (ADR-004): **v1 is personal and minimal-UX** — Phases 0–3
for a technical user, target running on the owner's own MacBook
within days; the family installer/UX is v2. A literal Phase 0–1
runbook exists (setup.md) so the first Mac session is execution,
not design. **Update 2026-11-03:** Phase 0 was executed for real
during the Odrive recovery (OAuth client, 4 remotes, encrypted
config — on the old Mac), and the **Phase 1 mount layer is built**:
a stdlib settings parser, `kit-config`, and a working `kit-mount`
(start/stop/status + launchd agent generation), 11 passing tests.
Remaining before "live": the new-Mac checklist (install rclone,
copy the config, Keychain entry) and the on-Mac mount verification.
kit-sync / kit-doctor / kit-purge are still spec skeletons
(Phases 2–3). **Update 2026-11-04 (later):** the kit is now
**mount-only kit-wide** (ADR-005 — bisync parked pending real-use
evidence; Phase 3 shrinks to mount/cache health). A pre-install
external review of the mount-only packet came back the same day:
no data-loss findings, and its fix-before-install list has been
applied — strict settings validation (typos and non-boolean
values fail loudly), stale-mount recovery in the agent entry
point, an explicit kit-owned cache dir with the on-disk NFS
handle cache, LaunchAgents that only ever carry the standard
Keychain password command, `install.sh` failing loudly instead
of exiting 0, and a hermetic test suite (30 tests). Remaining
before "live": ns-4, the on-Mac verification — now including the
kill-and-recover check and the strengthened airplane-mode test
in setup.md Sections 6–7.
This project is deliberately **user-agnostic**: no personal accounts,
tokens, or data migrations live here. Per-person data recovery (e.g.
one user's unsynced odrive files) is an install-time concern handled
outside this project and never blocks the build.

## Project documents

| Role | What it holds | This project's file |
|---|---|---|
| orientation | The Compass: mission, current shape, doc map, reading order | compass.md (this file) |
| plan | Roadmap: phases, dependency order | roadmap.md |
| architecture | Structure truth: components, boundaries, safety invariants | architecture.md |
| design | Unsettled design thinking, statused entries | design.md |
| setup | Literal runbook: install rclone, config paths, mount-only install + verification | setup.md |
| decisions | Decision records (ADRs), one JSON file each | adr/ |
| user-facing | What this is, for people outside the project | README.md |

## Reading order

1. This compass.
2. roadmap.md — the phases and what promotes into next steps.
3. architecture.md — components and the safety invariants.
4. design.md — open design questions (fork evaluation lives here).
5. adr/ — settled decisions, so they are not re-litigated.

## Glossary

- **remote** — one cloud account as configured in rclone (e.g. one Google Drive login).
- **mount layer** — rclone nfsmount per remote: browse everything, files download into the VFS cache on open.
- **VFS cache** — rclone's on-disk cache of opened files; age/size eviction returns files to cloud-only, odrive-unsync style. Opportunistic offline, not a guarantee.
- **offline folder** — *(parked, ADR-005)* a real local folder kept in step with one cloud folder by bisync; the guaranteed-offline layer, if Phase 2 is ever revived.
- **sync-trash** — per-side backup directories that receive deleted/replaced files instead of destroying them; purged after the retention window.
- **sentinel** — the `RCLONE_TEST` file `--check-access` requires on both sides before bisync will run.
- **doctor** — the wrapper component that checks health and notifies instead of erroring at the user; while bisync is parked its scope is mount/cache health only (Phase 3).

## Change log

- 2026-11-02 — created at project scaffold; mission, doc map, and glossary set.
- 2026-11-04 — mission and glossary corrected to mount-only (ADR-005); pre-install review fixes recorded in Current shape.
