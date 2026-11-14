# Architecture — Pareto EasyMount Kit for Rclone

Structure truth: components, boundaries, and the safety invariants
every component must preserve. Settled choices live in adr/; this
doc describes the shape those choices produce.

## Components

- **installer** (`install.sh`) — guided setup: installs rclone,
  walks OAuth client creation, generates the settings file and the
  launchd agents, verifies with a dry-run. The only component a
  non-technical user ever runs directly.
- **settings** (`settings.yaml`, generated from
  `config/settings.example.yaml`) — the ONE file a user edits.
  Every runtime behavior below is assembled from it.
- **mount-manager** (`bin/kit-mount`) — starts/stops one rclone
  nfsmount per configured remote under launchd; applies the cache
  policy from settings.
- **sync-runner** (`bin/kit-sync`) — runs bisync for each configured
  offline folder with the ADR-002 safety stack; owns the lock that
  prevents overlapping runs.
- **doctor** (`bin/kit-doctor`) — health checks and self-healing:
  detects failed/locked/stale bisync states, performs guarded
  auto-resync, writes the plain-language status, sends notifications.
- **purger** (`bin/kit-purge`) — scheduled deletion of sync-trash
  contents and conflict-loser copies older than the retention window.
  Touches nothing else, ever.

## Data flow

settings.yaml → (installer / doctor) → launchd agents →
kit-mount / kit-sync / kit-purge → rclone → cloud accounts.
Logs and bisync state live under a per-user state directory;
`kit-doctor --status` renders them into one human summary.

## Boundary rules

- **Credentials never enter this repo or the settings file.**
  rclone's own config (`rclone.conf`) holds OAuth tokens; it is
  per-user, lives outside the kit, and is treated like a password.
- **The kit never weakens macOS security.** No macFUSE, no Reduced
  Security. Mounts use rclone's built-in NFS server on loopback.
- **No naked bisync.** There is no code path that runs bisync
  without the full safety stack; the flags are assembled in exactly
  one place (kit-sync) so they cannot drift between folders.
- **Purge is whitelist-only.** kit-purge can delete only inside
  configured sync-trash directories and files matching the
  configured conflict-loser suffix, and only past the retention age.
- **The doctor notifies; it does not improvise.** Any state it does
  not recognize becomes a notification, not an experiment.

## Safety invariants (from ADR-002)

1. `--max-delete` defaults to 5% (settings-overridable per folder).
2. Deletions/replacements always land in sync-trash first
   (`--backup-dir` per side); destruction happens only via the
   purger, after the retention window (default 30 days).
3. Conflicts resolve newer-wins; the loser is preserved as a
   suffixed copy and expires on the same retention schedule.
4. `--check-access` sentinel required on every bisync folder.
5. `--recover` and `--resilient` are always on.
6. A guarded resync (doctor) dry-runs first and aborts + notifies
   if the dry run exceeds the deletion threshold.
