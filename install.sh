#!/bin/sh
# install.sh — guided setup. SKELETON (roadmap Phase 4 shape, built
# incrementally from Phase 0). NOT the install path for v1: the v1
# install is the manual runbook (setup.md) plus bin/kit-mount.
#
# Intended flow for a non-technical user:
#   1. check/install rclone (Homebrew on macOS)
#   2. walk through creating the user's OWN Google OAuth client ID
#      (open the exact Google Cloud Console pages, in order) and
#      PUBLISHING the OAuth app — Testing-mode apps get refresh
#      tokens expired by Google after 7 days
#   3. `rclone config` per account, one browser Allow click each
#   4. generate settings.yaml from the template with sane defaults
#   5. install the mount LaunchAgents (mount layer only — the
#      bisync offline layer is PARKED per ADR-005 and installs
#      nothing)
#   6. verify: mount one remote, show the summary
#
# TODO(phase-0): steps 1-3 for a single account, by hand first.
set -eu
echo "install.sh: skeleton — guided flow not implemented yet; use setup.md" >&2
exit 1
