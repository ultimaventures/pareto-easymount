# Design notes — Rclone Sync Kit (working title)

Unsettled thinking, statused per entry. When an entry settles, it
becomes an ADR and this entry is marked adopted with the ADR id.

## D1 — Build fresh vs fork vs adopt (status: adopted — ADR-003, 2026-11-02)

Both candidates were cloned and read on 2026-11-02 (license,
activity, structure, core scripts, config models).

**rclone-bisync-launchd-macos** (GitHub, nocturnum91). MIT.
~2,200 LOC of shell: install/uninstall, a doctor, templates that
generate per-setup sync/watch scripts and launchd plists, fswatch
real-time triggers, i18n (en/ko), a sandbox integration test.
Single author; young repo (2026); last commit 2026-05-08.
Its sync template assembles nearly the same safety stack as
ADR-002 — `--check-access`, `--resilient`, `--recover`,
`--max-delete` (configurable %), `--conflict-resolve newer`,
shlock concurrency guard — an independent convergence that
validates our design. Divergences: backup-dir is optional there,
mandatory here; its doctor is deliberately read-only while ours
must self-heal (guarded resync); its config model is
install-time code generation from templates, ours is one settings
file driving shared runners; it has no mount layer and no purger.

**SyncTray** (GitHub, mthines). MIT. ~52,600 LOC: a native Swift
menu-bar app + FinderSync extension + release tooling. Four
authors, very active (v0.133.0, 2026-10-26; Homebrew cask;
written-up failure analyses in-repo). Config is file-based
(per-profile JSON with a published JSON Schema, CLI control,
profiles creatable by dropping a file). It is the family-UX end
state — setup wizard, Finder badges, Available Offline — and has
a File Provider streaming design in progress. It is also beta,
moving fast enough that any fork is obsolete on arrival, and
adopting it means maintaining a large Swift codebase.

**Recommendation: build fresh, borrow openly.** The kit's real
asset is the settings schema + safety invariants, and the wrapper
is inherently small (the launchd project implements a similar
scope in ~2,200 LOC). Forking the launchd project would mean
rewriting exactly the parts that differ (doctor, config model,
mandatory backup-dir, mount layer, purger) — adaptation costs
what a rewrite costs, and inherits a single-author project's
shape. Forking SyncTray is disproportionate to a shareable
script kit. Instead: read the launchd project as the reference
implementation (watcher debounce, shlock guard, sandbox test
pattern), lift small pieces under MIT with attribution where
genuinely useful, treat SyncTray as the UX north star — and note
its droppable profile JSON makes future interop cheap if it
matures into the family-facing layer.

## D2 — Settings format (status: exploring)

YAML (human-editable, matches the owner's other projects) vs TOML
vs a shell-style env file. Lean: YAML, one file, commented template
(`config/settings.example.yaml` is the working draft of the schema).

## D3 — Doctor notifications (status: exploring)

v1 options: macOS native notifications (osascript /
terminal-notifier), a status file + menu-bar item (SyncTray envy),
or log-only. Lean: native notifications + `kit-doctor --status`
for v1; anything more is Phase 4 polish.

## D4 — Mount cache defaults (status: exploring)

Tension: a long `--vfs-cache-max-age` and large `--vfs-cache-max-size`
make the mount layer feel like odrive (recent files just work,
offline included) but eat disk; tight values save disk and surprise
users offline. Lean: max-age 30 days, max-size generous (per-remote
setting), because the kit's promise is odrive-like behavior, and
disk is cheaper than confusion.

## D5 — No-terminal family installer + shared OAuth client (status: exploring, 2026-11-04)

Question (owner, 2026-11-04): can a family member set up without
Terminal — the kit builds their `rclone.conf` using a *separate*
client ID/secret the owner created for others (same Google Cloud
project as the owner's own client, so revoking it doesn't touch
the owner's machine), opens the browser for account sign-in, then
loops "add another Drive account?" — and could a public
open-source release ship a client ID/secret anyone can use?

Findings (checked 2026-11-04 against Google + rclone docs):

- **Mechanics: yes.** Everything the interactive `rclone config`
  flow asks is scriptable behind a GUI/dialog wrapper:
  `rclone config create <name> drive client_id=… client_secret=…
  scope=drive` opens the browser (localhost callback on
  127.0.0.1:53682), the user signs in and clicks Allow, and the
  token lands in `rclone.conf` automatically. A loop re-runs it
  per account with a fresh remote name. The remaining v1 manual
  steps (config password + Keychain entry, writing
  `settings.yaml`, loading the mount agents, verify with
  `rclone lsd`) are all command/file operations a wrapper can do
  from dialog prompts — no terminal typing. This is Phase 4
  (v2, per the v1-scope decision ADR-004); nothing here changes v1.
- **Separate family client, same project: yes, and revocation
  separation works as the owner hoped.** A project can hold
  multiple Desktop-app OAuth clients. Deleting one client kills
  calls made with its access/refresh tokens and nothing else —
  Google documents that other clients in the same project are
  unaffected. So the family's remotes die, the owner's don't.
- **But quota is per *project*, not per client.** All clients in
  the project draw on one Drive API quota bucket (default
  ~10 transactions/sec). Family-scale use won't notice; it's the
  reason a *public* shared client is a different animal (below).
  Quota isolation would require a separate project, not just a
  separate client.
- **The client secret is not the crown jewel.** For Desktop-app
  clients Google's own model says the app "cannot keep secrets"
  (public client; PKCE is the real protection). The secret alone
  grants nothing — access needs a token, and tokens are minted
  only when a user signs in and consents, and then live only in
  that user's own `rclone.conf`. The owner never sees family
  tokens and gets no access to family Drives. Real residual
  risks of sharing a client: impersonation (someone presents a
  consent screen wearing the app's name/branding), abuse or ToS
  violations committed *as* the project (Google can restrict or
  suspend the project — which would take the owner's own client
  down with it, since it's the same project), and the developer
  contact email showing on the consent screen.
- **Public release: allowed in principle, walled in practice.**
  Precedent is strong (rclone itself shipped a shared client for
  years). BUT the kit requests the full `drive` scope, which
  Google classifies as a **restricted** scope. An unverified app
  requesting sensitive/restricted scopes is capped at **100 new
  users over the lifetime of the project** (cannot be reset) and
  shows the "unverified app" warning. Past that, Google requires
  OAuth verification for the restricted scope (branding, privacy
  policy, homepage/domain, scope justification, demo video;
  ~6-week estimate) plus annual re-verification; the annual
  third-party security assessment (CASA) applies to apps that
  can access restricted data *from or through a third-party
  server* — a purely local app whose Drive data never leaves the
  user's device has an argument it's out of CASA scope, but
  that's Google's call, not ours. Distribution mechanics also
  matter: **never commit the shared secret to a public repo**
  (GitHub secret scanning reports Google client secrets to
  Google, which can revoke them; git history is permanent) —
  ship it inside the release package instead, like rclone does.
- **Net lean:** family handoff = new design work, no blocker —
  a dedicated "family" client in the same project, wrapped
  installer, loop per account. Public shared client = fine for
  a small unverified release (≤100 users, warning screen); a
  genuinely public launch is a verification project, and a
  *separate* Google Cloud project from the owner's personal one
  is strongly advised so public abuse/quota can't touch the
  owner's own sync. Feeds the open name-and-licence decision
  (dec-2) — the licence/client question and the name question
  will likely settle together before any public repo.

## D6 — Public release economics, quota, and prior art (status: exploring, 2026-11-04)

Follow-up research to D5 (owner questions, 2026-11-04, checked
against Google Drive API limits page, Google OAuth verification
FAQ / restricted-scope verification page, CASA assessor pricing,
and the existing rclone GUI landscape the same day).

- **Verification cost — Google charges $0; the assessor and the
  plumbing are the costs.** Google states it does not charge for
  verification or for the security assessment; CASA (Cloud
  Application Security Assessment) is paid to an authorised
  assessor. Whether CASA is even required is Google's call after
  submission: the published rule requires it only if the app can
  access restricted data *from or through a third-party server*.
  This kit is local-only (data never reaches a developer server),
  which is the strongest exemption argument — but recent Google
  community guidance says local-only does not *automatically*
  waive it. Budget bands (published TAC Security list prices,
  Nov 2026): AL1/Tier 2 self-assessment ≈ $675–$855/yr
  (broader quotes $540–$1,800/yr); AL2/Tier 3 full lab ≈
  $4,500–$5,400/yr (some labs quote $5k–$15k). Either way it
  renews **every 12 months**, with re-verification. Plus:
  verified domain + homepage + privacy-policy URLs (domain
  ~$10–20/yr, hosting can be free), a scope-justification demo
  video, and ~6 weeks elapsed for restricted verification.
  Apple Developer ($99/yr) for a signed/notarised Mac installer
  is a separate, parallel public-release cost.
- **Prior art — yes, repeatedly, and none solved setup.**
  rclone's own Web GUI (experimental), RcloneBrowser (open
  source; upstream gone/deprecated), RcloneView (Bdrive,
  proprietary freemium — the closest commercial attempt),
  Rclone UI / Rclone Explorer, SyncTray (MIT, macOS menu-bar,
  the kit's own D1 reference), and rclone-bisync-launchd-macos
  (shell templates, D1). Pattern: they GUI the *file operations*
  and leave the hard part — Google OAuth / creating a Cloud
  project / choosing a client ID — to `rclone config` or a
  bring-your-own-client instruction. That is not an oversight:
  any tool shipping a shared client hits the same 100-user wall
  and shared-quota wall in D5, and bisync (the only true
  two-way-sync layer) is still documented by rclone itself as
  an advanced command where misuse "can result in data loss."
  The unsolved niche is specifically *safe, no-terminal setup +
  safety-wrapped sync*, not "a window on rclone."
- **Drive API limits (new quota-unit model, projects created
  on/after 2026-05-01; older projects keep legacy quotas).**
  Per-minute per project: 1,000,000 quota units. Per-minute
  per user per project: 325,000 (≈3 heavy users can saturate
  the project). Method costs: read/get 5, list 100, edit 50,
  download 200. Daily per project: 1 TB egress before charges,
  and a 400,000,000-unit daily billing threshold that Google
  says **cannot be increased**. Per-user (not project): 750 GB
  upload/day. So the limits are *both* rate (per-minute →
  403/429 + exponential backoff, resets each minute) *and*
  daily-volume (units + egress bytes → planned charges later
  in 2026, 90 days' notice promised, pricing not yet published)
  — not a lifetime/total cap, and they block *activity*, not
  sign-ups (the sign-up blocker is the separate OAuth 100-user
  cap). Per-minute quotas can be *requested* higher in the
  Cloud console (not guaranteed, no open-source fast track
  found); rclone itself is retiring its shared client during
  2026 because a shared bucket does not scale — the strongest
  available evidence Google does not solve this for OSS.
- **What that means at 10–15 GB per user.** Bytes are not the
  driver, file count is — a download costs 200 units whatever
  its size. A 12.5 GB account with ~5,000 files ≈ ~1M units for
  a full initial download; with ~50,000 small files ≈ ~10M
  units. So one day's 400M-unit threshold covers roughly
  40–400 full initial syncs, while the 1 TB egress threshold
  covers only ~65–100 full 12.5 GB downloads/day. Steady-state
  sync (changes/list polling) is orders of magnitude cheaper
  than initial sync — the danger window is a launch spike of
  simultaneous first syncs, not normal use.
- **Therefore: build throttling into the kit regardless.**
  Conservative defaults for any shared-client build:
  `--tpslimit` ~8 with low burst, Drive pacer minimum sleep,
  `--transfers 4` / `--checkers 8`, `--fast-list`, directory
  cache / changes polling instead of full recursive scans,
  `--drive-stop-on-upload-limit`, staggered/jittered scheduled
  bisync (never all installs at :00), mounts and bisync folders
  not full-scanning simultaneously. rclone's backoff helps, but
  it reacts after a 403; the kit's job is not to generate it.
  Structural mitigation beats tuning: a guided
  bring-your-own-client path gives each heavy user their own
  project quota bucket, leaving the shared client as a
  convenience tier.
- **The downside / maintenance ledger (the Q4 answer).**
  (1) Success-is-failure quota commons: a viral week burns the
  shared bucket on initial syncs and everyone's sync breaks.
  (2) Project-suspension blast radius: abuse *as* the project
  can get it restricted, killing every user on that client at
  once (hence D5's separate-project rule). (3) Support is the
  real product: a sync tool's failures read as data loss,
  "easy" users are least able to debug token expiry, mount or
  launchd breakage, and every macOS / rclone / Google-policy
  change (the May 2026 quota-model change is the template)
  becomes the maintainer's emergency. (4) Recurring annual
  treadmill: re-verification (+ CASA if imposed), Apple cert,
  domain, secret rotation — a leaked/committed shared secret
  can be revoked by GitHub secret scanning and a rotation
  breaks installs. (5) Named-developer liability: the consent
  screen, privacy policy, Limited Use and delete-on-request
  duties carry the maintainer's name/contact. (6) Scope creep
  pressure: OneDrive/Dropbox/Windows each bring their own app
  review and mount stack.
- **Net lean:** the easy win is real at ≤100 users. Past that,
  do not choose between "shared client" and "nothing" — ship
  two paths if this goes public: shared client (verified,
  separate project, throttled defaults) for convenience, and
  a guided bring-your-own-client installer as the unlimited,
  quota-isolated path. The public-model choice is raised as a
  new decision feeding dec-2.

## D7 — Scope cuts and launcher form for a public edition (status: exploring, 2026-11-04)

Owner questions/proposals, 2026-11-04. Recorded as exploration,
NOT decisions — the owner asked and floated; nothing here is
adopted until he says so.

- **Correction to D6's framing: bring-your-own-client already
  exists.** rclone's official "Making your own client ID" guide
  plus a crowd of 2026 third-party walkthroughs ARE the BYO
  path — for a technical user. They assume comfort with the
  Google Cloud console, a terminal `rclone config` session, and
  surviving the traps (Testing-mode 7-day token expiry; Publish
  greyed out until Branding has homepage + privacy-policy
  URLs). So a "guided BYO" installer does not invent BYO; its
  only value is hand-holding + automating everything *around*
  the console steps. Hard limit on that automation: consent
  screens / OAuth clients cannot be created by a script or a
  service account — a human must click through the console —
  so guided BYO still contains ~10 minutes of supervised
  console work (installer opens the right pages in order,
  explains each screen, waits, then takes the pasted client
  ID/secret and does all remaining steps itself). Honest
  positioning: "we walk you through Google's part, we do the
  rest," not "no Google console ever."
- **Proposal: public edition is mount-only — cut bisync /
  always-local folders for non-technical users.** Strong lean
  YES for the public edition, for three reasons. (1) It deletes
  the highest-liability subsystem before it is built: bisync
  is still skeleton/spec-only (Phase 2), and cutting it also
  cuts most of the doctor's self-healing, the purger, the
  sync-trash/conflict machinery, and most of the Phase 5
  failure drills. Mount-layer failures degrade to "file not
  downloaded yet / cache cleared, re-download," not two-way
  deletion propagation. (2) The owner's proposed replacement
  already exists in the kit: settings carry mount cache
  `max_age: 720h` (30 days) + `max_size: 20G`. Verified rclone
  semantics: max-age is time *since last access* (the timer
  resets on access; a checker runs every minute), open or
  not-yet-uploaded files are never evicted, and the size cap
  can evict sooner, least-recently-accessed first. So the
  user-facing promise must be worded "files you haven't opened
  in 30 days are removed from this computer (they stay in
  Drive)," as a tendency with a size override — not a precise
  per-file guarantee. (3) The referral for people who truly
  need guaranteed-offline is real: Google Drive for Desktop
  streaming offers per-folder "Available offline" pinning and
  its mirror mode keeps everything local (at the known costs:
  4-account cap, full-copy disk use); technical users can
  self-run bisync via the tutorials, exactly parallel to BYO.
  **Boundary:** this cut is scoped to the *public* edition.
  The owner's own requirement (2026-11-02) that some of *his*
  folders MUST work offline stands, and cache presence is
  opportunistic, not a guarantee — so Phase 2 bisync remains
  in the personal kit / an advanced, self-supported option,
  not in the non-technical product. What the public edition
  loses, stated plainly: no pinning — no "keep this folder on
  the plane" button. Raised as dec-5.
- **Proposal: no native app — a downloaded double-click
  launcher, Mac and Windows.** The kit already is not an app
  (scripts + generated launchd agents), so a launcher is the
  natural form, and a native menu-bar app stays v2 polish
  (the SyncTray lesson). Shape: NOT literally one file for
  both systems — one download (zip / OS-detecting download
  page) containing `Install-Mac.command` and
  `Install-Windows.bat`, each a thin bootstrap over the same
  rclone commands: fetch/verify rclone, run the
  `rclone config create` browser loop per account, write the
  settings file, install autostart, start mounts, verify.
  Frictions that survive the form, honestly: (a) Mac —
  downloads are quarantined, an unsigned `.command` needs a
  right-click → Open the first time (signing/notarisation
  removes it, at the $99/yr from D6), the launcher opens a
  Terminal window, and the zip must preserve the execute bit.
  (b) Windows is a *port*, not a recompile — `rclone mount`
  there requires installing the WinFsp driver (an
  administrator/UAC prompt and a separate MSI), autostart is
  Task Scheduler / startup entries instead of launchd, mounts
  are drive letters, and unsigned downloads meet SmartScreen
  ("Windows protected your PC" → More info → Run anyway);
  prefer a `.bat` bootstrap (PowerShell scripts hit execution
  policy). Estimate, labelled as such: Windows adds roughly a
  third to a half again the Mac launcher's effort, mostly in
  mount/autostart/testing, not in the OAuth loop, which is
  identical. (c) Both: a script that downloads a binary, writes
  a credential config, and installs autostart is shaped exactly
  like malware to scanners and to cautious users — open source,
  checksums, and echoing every command it runs are the
  mitigations short of signing. Lean: Mac launcher first (the
  machinery underneath is already built), Windows as a
  follow-on phase once demand is proven. Raised as dec-6.

- **Addendum (owner, later 2026-11-04): the personal bisync
  need is itself now in question.** Owner: "I'm not sure that
  I need bisync for my personal kit either. The files I will
  want to have available offline will be the files I use the
  most. And, with the availability of mobile hotspots and wifi
  everywhere, connecting to the internet to download an offline
  version is easy." Recorded as a *leaning under
  reconsideration*, NOT a decision — it revises the 2026-11-02
  requirement ("some folders MUST work offline") that put
  bisync in ADR-001's architecture, so dec-5's scope may widen
  from "public edition only" to "the whole kit." The logic
  checks against the verified cache semantics: the working set
  and the cache set are the same set — most-used files are
  exactly what a 30-day since-last-access rule with
  least-recently-used size eviction keeps — and the hotspot is
  the fallback for the long tail. Residual cases the argument
  does NOT cover, for the record: (1) a file needed offline
  that has *not* been opened recently (travel/tax/medical
  documents are the classic shape) — mitigated by opening it
  once while connected, i.e. a pre-trip habit, not a system;
  (2) a cold cache (new machine, cleared cache) is offline-empty
  until re-warmed online; (3) the 20 GB size cap can evict a
  wanted file early if the working set is video-heavy;
  (4) **unverified**: whether cached files remain *reachable*
  through the mount after a reboot with no network at all
  (directory listings are memory-cached; the mount process
  dying on sleep/logout/crash is a known nfsmount trait) —
  this is the load-bearing unknown and belongs in the ns-4
  on-Mac verification as an explicit airplane-mode-after-reboot
  test. Cheap escape hatch that is NOT bisync, if a guaranteed
  folder is ever needed ad hoc: a one-way download copy
  (`rclone copy`, never deletes, no two-way state) of a chosen
  folder to a plain local folder before a trip. If the leaning
  is adopted, consequences to execute then (not now): ADR-002
  superseded as moot, roadmap Phases 2/3/5 shrink or vanish,
  architecture loses sync-runner/purger, settings lose
  `offline_folders`/`safety`/`trash`, and v1 becomes
  mount-verification (ns-4) away from done. Suggested evidence
  rule before adopting: run mount-only through real use; a
  single offline miss that a hotspot could not fix quickly is
  the data point that revives Phase 2.
  **Resolution (2026-11-04, same day): the owner adopted the
  parking form of this leaning — ADR-005.** Mount-only kit-wide
  for now; Phase 2 parked (roadmap marked); ADR-002 stays in
  force, dormant, NOT superseded, because parking is not
  dropping; the airplane-mode-after-reboot test is now a
  required step in setup.md section 4; dec-5 closed by ADR-005.
  The permanent-drop consequences listed above remain unexecuted
  and belong to a future decision taken on real-use evidence.
