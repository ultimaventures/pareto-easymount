# Setup runbook — v1 on the owner's Mac (Phase 0–1, by hand)

The literal path from nothing to a verified **mount-only** install:
rclone in place, an encrypted config whose remotes answer, one
account mounted and proven, then all accounts under launchd.
Written to be followed at the Mac; every step has its verify check.
This runbook is also the raw material the v2 installer will
automate — note anything that differs from what's written, the
same day.

The kit is mount-only (ADR-005, 2026-11-04): there is no sync
layer to set up. Section 8 (the old bisync smoke test) is parked
and exists only so a revived Phase 2 doesn't start from scratch.

Conventions: run in Terminal on the new MacBook Pro. `gdrive1` is
the example remote name for a first (throwaway) Google account on
the fresh-setup path; the owner's real remotes are the ones in his
settings file (`gdrive-business` is his first smoke-test remote).

## 0. Prerequisites and rclone itself

**Where the kit lives matters.** Unzip the kit somewhere
unprotected — your home folder itself (e.g. `~/rclone-sync-kit`)
or `~/.local/share` are both fine. Do NOT put it inside
`~/Documents`, `~/Desktop`, or `~/Downloads`: macOS privacy
controls (TCC) can deny a launchd-run program access to files in
those folders, including the kit's own scripts, and the login
agents then fail silently with no useful error. If your kit is
already in one of those places, move the whole folder to your
home folder before continuing — nothing inside it is tied to its
location.

Prerequisites: an admin account on the Mac, and Homebrew. Check:

```sh
command -v brew       # verify: prints a path (e.g. /opt/homebrew/bin/brew)
```

If it prints nothing, install Homebrew first (https://brew.sh),
open a fresh Terminal, and re-check — the rest of this runbook
assumes `brew` works.

```sh
brew install rclone
rclone version              # verify: prints a version, no error
rclone nfsmount --help >/dev/null && echo nfsmount-ok
                            # verify: prints nfsmount-ok — proves this
                            # rclone build actually has the NFS mount
                            # command the whole kit is built on
```

## 1. Choose ONE config path — do not do both

Everything else needs `~/.config/rclone/rclone.conf`. It gets
there exactly one of two ways:

- **Path A — transfer an existing config** (the owner's new-Mac
  move: the config already exists, encrypted, with all remotes
  working on the old Mac). Follow Path A below, then Section 4.
- **Path B — create it fresh** (a new user, or a config that
  doesn't exist yet). Follow Sections 2–3, then Section 4.

Running `rclone config` fresh on a machine where a transferred
config belongs (or vice versa) creates two competing truths about
what the remotes are. Pick one.

### Path A — transfer the existing encrypted config

1. On the old Mac, confirm the source file is the encrypted one
   you actually use: `rclone config file` prints its path
   (normally `~/.config/rclone/rclone.conf`).
2. Copy that one file to the same path on the new Mac over a
   local, encrypted channel (AirDrop between the two Macs, a
   direct cable/share, or an encrypted USB stick). Never email it
   or drop it in a synced folder — even encrypted, it is a
   password-grade file.
3. On the new Mac: `chmod 600 ~/.config/rclone/rclone.conf`.
4. Continue at Section 4 — the Keychain entry does NOT travel
   with the file and must be recreated on the new Mac before
   anything can decrypt the config.

## 2. Create your own Google OAuth client (Path B only, once per person)

rclone's shared client ID is rate-limited and is being retired
during 2026; your own is required in practice. It serves ALL your
Google accounts — you do this once, not per account.

1. Go to https://console.cloud.google.com/ and create a project
   (any name, e.g. `your-cloud-project`).
2. **APIs & Services → Library** → enable **Google Drive API**.
3. **APIs & Services → OAuth consent screen** → choose
   **External**, set an app name and your email as support contact.
4. **Complete the Branding page — required before publishing will
   unlock.** Since late August 2026, Google won't enable the
   Publish button until Branding has all of:
   - **Application home page** — a public URL describing the app
   - **Application privacy policy link** — a public URL
   - **Authorized domains** — the domain those two URLs live on

   Those two pages are NOT in this kit. The owner already has his
   (drafted during the odrive recovery, hosted on GitHub Pages).
   Starting fresh: write two minimal truthful pages — the home
   page says what the app is (a personal rclone setup) and who
   runs it; the privacy page says the app runs entirely on your
   own computer, has no server, and sends data only between your
   computer and your own cloud accounts. Host them anywhere
   public and free — the 3-minute route is GitHub Pages: create
   a public repo, upload both files, Settings → Pages → deploy
   from the main branch. Your URLs will look like
   `https://<you>.github.io/<repo>/` and
   `https://<you>.github.io/<repo>/privacy.html`; the authorized
   domain is `github.io`. Paste the URLs into Branding, add the
   domain, **Save**. (Google's policy says the homepage should be
   on a domain you own and verified — but ownership is only
   actually checked if you submit for brand *verification*, which
   a personal app never needs; publishing itself doesn't check.)
5. **Publish the app** (Testing → In production). Do not skip this:
   an app left in Testing gets its refresh tokens expired by Google
   after **7 days**, and syncs start failing weekly. Publishing
   without Google verification is fine for personal use — each
   account just clicks through an "unverified app" warning once.
   Order matters: publish BEFORE creating any remotes — a token
   minted while the app was in Testing keeps its 7-day expiry even
   after you publish, so a remote created too early has to be
   re-authenticated (`rclone config reconnect <remote>:`).
6. **APIs & Services → Credentials → Create credentials → OAuth
   client ID** → application type **Desktop app** → copy the
   **Client ID** and **Client Secret** into your password manager.

## 3. Configure the first account (Path B only)

```sh
rclone config
```

**Do not paste the answer key below into Terminal** — type
`rclone config` alone and answer the prompts one at a time as they
appear (interactive zsh doesn't treat `#` lines as comments, and
pasting the block causes `zsh: parse error near '\n'`; Ctrl-C and
retype if you hit it). The answers, in order:

- `n` — New remote; name: `gdrive1`; Storage: `drive`
- client_id: *paste from step 2.6*
- client_secret: *paste from step 2.6*
- scope: `1` (full access)
- root_folder_id: *(blank)*; service_account_file: *(blank)*
- Edit advanced config: `n`
- Use web browser to authenticate: `y`

The browser opens: sign in to the throwaway account → (unverified
app warning → **Advanced → Go to project**) → **Allow**.

Verify:

```sh
rclone lsd gdrive1:        # lists the account's top-level folders
rclone about gdrive1:      # shows quota — proves the token works
```

Keep in mind: `~/.config/rclone/rclone.conf` now holds a token
with full access to that Drive. It is a password-grade file —
never screenshot it, share it, or commit it anywhere.

## 4. Protect the config, then PROVE it works (both paths)

The tokens in `rclone.conf` matter far more than the client ID or
secret (a Desktop-app secret is barely a secret; the tokens are
full-access keys that don't expire).

**Path B:** encrypt the config now:

```sh
rclone config     # s) Set configuration password → a) Add Password
```

**Path A:** the file arrives encrypted already — do not set a
second password.

**Both paths:** store the config password in the new Mac's
Keychain (Path A: recreate it — Keychain entries don't travel
with the file) and let rclone fetch it at runtime, so no plaintext
secret sits on disk:

```sh
security add-generic-password -a rclone -s rclone.conf -w   # paste the config password
export RCLONE_PASSWORD_COMMAND="/usr/bin/security find-generic-password -a rclone -s rclone.conf -w"
```

Put the export in `~/.zshrc` — **exactly** that command; the
kit's LaunchAgents hardcode the same string and refuse any other
value, so a shell holding a different (e.g. literal-password)
command can never leak it into a plist. Keep a second copy of
the config password in your password manager — the Keychain is
the runtime source, not the only copy. What this protects
against: theft or leakage of the file itself (stolen disk,
synced dotfiles, backups). What it does not: malware already
running as you on an unlocked Mac can ask the Keychain too.
FileVault stays on underneath it all.

Now prove all of it, in a **fresh shell** (this is the check that
catches a `.zshrc` typo, a missing Keychain entry, or an
unencrypted file):

```sh
zsh -lic 'rclone config encryption check && rclone listremotes'
# verify: encryption check passes, and your remotes list
# (names end in ':' — settings files use the same names without it)
rclone lsd <first-remote>:     # verify: folders list — token + password path work
```

**Plaintext-copy audit (once, at install):** search the old Mac,
the transfer medium, Downloads folders, and any synced folders
for other copies of `rclone.conf`. Delete staging/transfer
copies (delete, then empty the Trash). If a copy turns up that
predates the config being encrypted — including inside an old
backup you can't edit — treat those tokens as exposed: after the
install verifies, run `rclone config reconnect <remote>:` for
each affected remote to mint fresh tokens.

## 4A. Add a OneDrive or Dropbox remote (optional — any time)

The kit mounts **any** remote named in the settings file — the
provider makes no difference to the mount layer. Google accounts
come from Sections 2–3 (Path B) or arrive with the transferred
config (Path A); OneDrive and Dropbox accounts are added with
`rclone config` whenever you like — before the smoke test, or
months later. Both are noticeably simpler than Google: there is
**no cloud project to create and no client ID of your own** —
rclone's built-in app registration works for both (a personal
client ID only becomes interesting if you ever hit throttling).

If `rclone config` asks for a password before showing its menu,
that's your encrypted-config password from Section 4 — type it
(it's unlocking the config file, not asking you to invent one).

Names follow the same rule as the Google remotes: no spaces, one
remote per account. Suggested: `onedrive-personal`,
`onedrive-legacy`, `dropbox-personal`. Have two OneDrive
accounts? Run the OneDrive steps twice with two different names,
signing in to the matching Microsoft account each time.

As in Section 3: type `rclone config` alone and answer the
prompts one at a time — do not paste the answer key.

**OneDrive** — the answers, in order:

- `n` — New remote; name: `onedrive-personal`; Storage: `onedrive`
- (If it asks for a region: press Enter for the default, global.)
- client_id: *(blank)*; client_secret: *(blank)*
- Edit advanced config: `n`
- Use web browser to authenticate: `y`

The browser opens: sign in to the Microsoft account for this
remote and accept the permissions rclone asks for (read/write
access to that account's files — that's the access the mount
needs). Back in Terminal:

- Choose connection type: `1` (OneDrive Personal or Business)
- Found 1 drives — choose: `0`
- Is that okay: `y`; Keep this remote: `y`; then `q` to quit.

(Work/school accounts only: if sign-in ends with an
"admin approval required" message, your organisation blocks
third-party apps — that's their policy, not a kit fault.
Personal Microsoft accounts are unaffected.)

**Dropbox** — the answers, in order:

- `n` — New remote; name: `dropbox-personal`; Storage: `dropbox`
- App Key: *(blank)*; App Secret: *(blank)*

Terminal then shows a `dropbox.com` authorisation link. Open it
(some versions open the browser for you), sign in to the Dropbox
account for this remote, and click **Allow**. Dropbox displays a
code — paste it back at the `Enter the code:` prompt. Keep this
remote: `y`; then `q` to quit.

Verify each new remote the same way as a Google one:

```sh
rclone lsd onedrive-personal:    # top-level folders list
rclone about onedrive-personal:  # quota — proves the token works
rclone lsd dropbox-personal:
rclone about dropbox-personal:
```

Then:

- The new tokens were written into the same encrypted
  `rclone.conf` — there is no extra encryption step. Re-run the
  Section 4 fresh-shell check if you want the proof.
- Add each new name to `config/settings.yaml` (exact name,
  `mount: true`) before Section 6, and the kit will mount it
  alongside the Google accounts. If the Section 6 agents are
  already loaded when you add an account later, re-run
  `kit-mount agents write` and `kit-mount agents load` after
  editing the settings — the agents are generated from the file.
- Sections 5–6 work with any of these remotes substituted for
  the Google example. Section 7 (offline) only needs running
  once — the cache behaviour is rclone's, not the provider's.

## 5. Manual mount smoke test (read-only first)

Before the kit touches anything, prove rclone itself can mount.
Substitute your first remote for `gdrive1` if you came via Path A.

```sh
mkdir -p ~/Cloud/gdrive1
rclone nfsmount gdrive1: ~/Cloud/gdrive1 --vfs-cache-mode full \
  --cache-dir "$HOME/Library/Caches/SyncKit/rclone" \
  --nfs-cache-type disk --read-only --daemon
mount | grep " on $HOME/Cloud/gdrive1 "     # verify: a line prints —
                            # the mount is real. An `ls` of an
                            # empty-looking folder is NOT proof:
                            # a failed mount leaves an empty local
                            # folder that lists "successfully".
ls ~/Cloud/gdrive1          # now verify contents: Drive folders appear
```

Open one file from Finder and confirm it displays. Read-only is
deliberate for this first test — nothing can be written back
until the plain kit mount in Section 6. Then stop the test mount:

```sh
umount ~/Cloud/gdrive1      # if it refuses (busy/stale):
umount -f ~/Cloud/gdrive1   # force is safe here — the mount was read-only
```

## 6. The mount layer for real (kit-mount)

From the kit folder. First, the settings file:

```sh
ls config/settings.yaml     # if it's missing:
cp config/settings.example.yaml config/settings.yaml
```

Edit `config/settings.yaml` so its remote names match
`rclone listremotes` **exactly** (minus the trailing colon), with
`mount: true` for the accounts you want in Finder. (The owner's
instance file already exists with `gdrive-personal`, `gdrive-business`,
`gdrive-work`, `gdrive-family` — verify it rather than
copying over it.)

```sh
bin/kit-config --check            # verify: "ok: ... is valid" — the
                                  # parser is strict: typos, non-boolean
                                  # mount flags and bad values all fail here
bin/kit-mount status              # nothing mounted yet
bin/kit-mount --read-only start gdrive-business
                                  # smoke: ONE remote, read-only first
mount | grep " on $HOME/Cloud/gdrive-business "   # verify: mount is real
bin/kit-mount stop gdrive-business
bin/kit-mount start gdrive-business    # same remote, read-write
```

Browse in Finder; opening a file downloads a real copy. Edit a
disposable file through the mount, save, and confirm the change
appears in Google Drive on the web. Then hand over to launchd:

```sh
bin/kit-mount stop gdrive-business
bin/kit-mount agents load         # all remotes: login mounts under
                                  # launchd (supervised, auto-restart)
bin/kit-mount status              # verify: MOUNTED + agent: yes, per remote
```

Why the agents don't need your PATH: launchd does not inherit your
Terminal's PATH (the list of folders the shell searches for
commands), and its default PATH does not include Homebrew's folder,
where rclone lives. The kit handles this itself: when the agents
are written, your shell resolves rclone's full address
(e.g. `/opt/homebrew/bin/rclone`) and that address is baked into
each agent, so login mounts work without any PATH setup. (This was
a real bug caught in external review — an earlier build let the
agent search the default PATH, found nothing, and crash-looped.)
If you ever move rclone (e.g. Homebrew prefix changes), re-run
`bin/kit-mount agents load` so the agents pick up the new address.

Everyday commands: `bin/kit-mount status` (mounted? agent? cache
size? per remote), `bin/kit-mount start|stop [name]`,
`bin/kit-mount stop <name> --force` (recover a stale mount whose
rclone died), `bin/kit-mount agents unload` (stop everything
permanently). Behavior comes entirely from
`config/settings.yaml`; the cache lives under
`~/Library/Caches/SyncKit/rclone` — remember it can hold
not-yet-uploaded changes, so don't delete it casually. Safety
properties worth knowing: kit-mount refuses to mount over a
non-empty real folder — on the `start` path **and** the agent
path — so a mount can never silently hide local files; and the
agent entry point (`kit-mount serve`) force-unmounts a mount
that is in the mount table but no longer responding before
restarting rclone, so a crashed rclone recovers instead of
crash-looping against its own stale mount. The `--dry-run` flag
on any subcommand prints exactly what it would do.

**Kill-and-recover check (required — the reviewer's single
highest-value manual test):**

1. Through the `gdrive-business` mount, create `SyncKitRecoveryTest.txt`
   with the current time in it. Confirm it appears in Google
   Drive on the web (proves the upload landed).
2. Find the mount's rclone process and kill it hard:
   `pgrep -fl "nfsmount gdrive-business:"` → `kill -9 <pid>`.
3. Wait ~60 seconds (launchd throttles restarts by 30s). Verify,
   without touching anything else:
   `launchctl print gui/$(id -u)/com.synckit.mount.gdrive-business`
   shows the job running again; `mount | grep " on $HOME/Cloud/gdrive-business "`
   prints; the test file opens through the mount.
4. Edit the test file through the mount again and confirm the
   new content reaches Google Drive on the web.
5. Record the result. If step 3 or 4 fails — especially if the
   mount hangs instead of recovering — that is real evidence
   about the mount-only design: run `bin/kit-mount stop gdrive-business --force`,
   then `bin/kit-mount agents unload` / `agents load` once to
   recover by hand, and report exactly what happened.

## Repeat installs — which checks are one-time, which are per-machine

(Owner's call, 2026-11-04, recorded as ADR-006 — the decision
record titled "Per-install smoke checks are the repeat
verification; the family installer must embed them": verification
stays manual for v1 — no `kit-verify` automation is being built —
and when the family installer is built, the per-install smoke
list below is embedded in it. The reasoning, so a future
installer doesn't re-derive it:)

- **One-time, design-level checks — this machine, once.** The
  kill-and-recover drill (Section 6) and the offline test
  (Section 7) validate the *design* — launchd supervision, NFS
  stale-mount recovery, and whether the cache really is an
  offline story on macOS. A pass here is evidence about the kit,
  not just this Mac. Repeat them only after a major macOS or
  rclone version change, or if a machine behaves oddly.
- **Per-install smoke checks — every machine, ~10 minutes.**
  The code is identical everywhere, but the *environment* is
  not: macOS and rclone versions, whether that rclone build has
  `nfsmount`, the Keychain entry and `.zshrc` export, remote
  names matching that person's accounts, mountpoints that don't
  collide with real folders. So on each new machine still run:
  the fresh-shell encryption proof (Section 4), `kit-config
  --check`, one read-only then read-write mount with the
  `mount | grep` verification, one edit round-trip confirmed in
  the cloud, and `agents load` + `status`. Skip the two drills
  above.
- **The code itself** is covered by the automated suite
  (`python3 tests/test_kit.py`) — run it after any change to
  the kit's scripts, on any machine, before installing.

## 7. Offline verification (required since ADR-005 — the kit is mount-only, so the cache IS the offline story; prove it)

1. **Prepare while online.** Open a few files through one mount
   so they are cached (one document, one photo, one larger file).
   Note the name of one file in the same Drive you have **never**
   opened — the negative control. Save checksums of the cached
   files somewhere outside the mounts:

   ```sh
   mkdir -p ~/offline-test
   shasum -a 256 ~/Cloud/gdrive-business/<doc> ~/Cloud/gdrive-business/<photo> \
     > ~/offline-test/checksums.txt
   ```

2. **Go truly offline and reboot.** Turn Wi-Fi off, unplug
   Ethernet, disable any hotspot/VPN, then reboot — do not just
   toggle Wi-Fi with the mounts already running; the question is
   whether the mounts come back and the cached files are
   reachable from a cold start with no network. After reboot,
   prove the network is really off:

   ```sh
   curl --max-time 5 -I https://www.google.com   # verify: FAILS (timeout / no route)
   ```

3. **Check the machinery before the files:**

   ```sh
   mount | grep " on $HOME/Cloud/gdrive-business "    # mount present?
   launchctl print gui/$(id -u)/com.synckit.mount.gdrive-business | head -20
                                                  # agent state = running?
   tail -20 ~/Library/Logs/SyncKit/mount-gdrive-business.log
                                                  # what did rclone say at startup?
   ```

4. **Check the cached files by checksum, not by preview**
   (Finder previews can come from Finder's own caches):

   ```sh
   cd ~/offline-test && shasum -a 256 -c checksums.txt
   # verify: every file reports OK
   ```

   Separately record whether **listing** works: the mount root,
   and one subfolder. (Open question, flagged by the reviewer:
   directory listings may fail offline even when cached file
   contents survive, because the directory cache lives in
   memory. Whatever happens is the answer — record it per level:
   root lists / subfolder lists / file opens / file fails.)

5. **Negative control.** Try to open the never-opened file.
   Expected: it fails. Give it 60 seconds; if an app is still
   spinning after that, force-quit the app and record "hangs"
   rather than "fails fast" — both are findings, they are not
   the same finding.

6. **Reconnect** and confirm the mounts recover on their own
   and the negative-control file now opens.

If step 4 fails at the listing level, mount-only has a real hole
and ADR-005's revival rule for Phase 2 gets its first evidence —
report the result either way so it lands in the project log.

## 8. Bisync smoke test (Phase 2 preview — PARKED per ADR-005; only if revived)

Use a throwaway folder pair until the safety drills have passed;
never rehearse on real documents.

```sh
mkdir -p ~/SyncTest && touch ~/SyncTest/RCLONE_TEST
rclone mkdir gdrive1:SyncTest && rclone touch gdrive1:SyncTest/RCLONE_TEST

# dry run first — read what it WOULD do
rclone bisync ~/SyncTest gdrive1:SyncTest --resync --check-access \
  --recover --resilient --max-delete 5% --conflict-resolve newer \
  --create-empty-src-dirs --dry-run -v

# then the real baseline run (drop --dry-run)
```

Add a file locally → run again (without `--resync`) → confirm it
appears in the web UI. Delete it in the web UI → run again →
confirm it's gone locally.

## Gotchas already known

- Weekly auth failures = the OAuth app is still in Testing
  (step 2.5). Publish it.
- `rclone about` failing with rate-limit errors on a fresh setup
  usually means the remote was created without your client ID.
- A mount that hangs Finder/`ls` after rclone died is a **stale
  mount**: `bin/kit-mount stop <name> --force` clears it. Under
  launchd the agent entry point does this automatically on
  restart; a manual `--daemon` mount has no supervisor, so the
  force flag is the recovery.
- An empty folder listing proves nothing about a mount — verify
  with `mount | grep` (Sections 5–6).
- Bisync refusing to run after an interrupted test is the lockout
  behaving as designed (parked Phase 2 only; see Section 8).
