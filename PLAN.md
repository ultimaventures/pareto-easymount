# Plan — next steps and open decisions

This file is the project's public plan. The status dashboard is generated
from it (plus the commit log and `adr/`), so keep it current **in the same
commit as the work itself**:

- A step is `- [ ] ns-N · text` while open, `- [x] ns-N · text` when done.
- A blocked step carries an indented `blocked-by: ns-X` (or `dec-N`) line.
- Citing a step ID in a commit subject — `feat: mount smoke test (ns-4)` —
  makes the dashboard count the step as done, no separate update needed.
- New steps get the next free `ns-N` ID. IDs are never reused.

## Next steps

- [ ] ns-4 · On-Mac verification: follow setup.md — transfer an existing
  encrypted rclone.conf securely (do NOT create it fresh), recreate the
  Keychain entry, fresh-shell encryption check; then a read-only mount
  smoke test on one remote, agents load, kill-and-recover check, Finder
  check, and the airplane-mode test; report friction for same-day runbook
  fixes
- [ ] ns-5 · Build the family installer (v2, roadmap Phase 4) with the
  ADR-006 per-install smoke checks embedded and plain-language pass/fail
  reporting; first field test is a non-technical family member installing
  unaided as the usability test
  blocked-by: ns-4

## Open decisions

These are tracked here until they are decided; a decision lands as an ADR
in `adr/` and is removed from this list in the same commit.

- [ ] dec-2 · Public name and license for sharing the kit (working title
  only so far; needed before any public repo or family handoff)
- [ ] dec-3 · Doctor notification channel for v1 (lean: macOS native
  notifications plus `kit-doctor --status`)
- [ ] dec-4 · Public release model: shared OAuth client only,
  bring-your-own-client only, or two-path (shared convenience + guided
  BYO). Shared clients past ~100 users need Google verification and share
  one quota bucket; BYO gives each user their own quota at the cost of a
  longer setup flow
- [ ] dec-6 · Public launcher form and platform order: double-click
  script launchers (Mac first, Windows follow-on) vs a native app
  (lean: script launchers, Mac first)
