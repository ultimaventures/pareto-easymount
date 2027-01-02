#!/usr/bin/env python3
"""Tests for the Sync Kit settings parser and kit-mount.

Run: python3 tests/test_kit.py   (stdlib only; a stub `rclone` on a
temp PATH records argv so command assembly is verified end-to-end
without touching any real account or mount.)

Hermetic by design: CLI tests run against a settings file written
into the temp dir, never the owner's git-ignored instance file —
the suite must pass on a fresh clone with no accounts configured.
"""

import importlib.util
import json
import os
import plistlib
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KIT, "lib"))
from kit_settings import (  # noqa: E402
    parse_settings_text, load_settings, mountable_remotes, SettingsError,
)

EXAMPLE = os.path.join(KIT, "config", "settings.example.yaml")
KIT_MOUNT = os.path.join(KIT, "bin", "kit-mount")
KIT_CONFIG = os.path.join(KIT, "bin", "kit-config")
INSTALL_SH = os.path.join(KIT, "install.sh")
DEFAULT_PW_CMD = "/usr/bin/security find-generic-password -a rclone -s rclone.conf -w"

FIXTURE_SETTINGS = """\
remotes:
  - name: gdrive-trees
    mount: true
  - name: gdrive-sci
    mount: true
  - name: gdrive-homeaway
    mount: true
  - name: gdrive-schultz
    mount: true

mount:
  base_dir: "~/Cloud"
  cache:
    mode: full
    max_age: 720h
    max_size: 20G
    dir: "~/Library/Caches/SyncKit/rclone"

offline_folders: []
"""


def load_text(text):
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
        fh.write(text)
        path = fh.name
    try:
        return load_settings(path)
    finally:
        os.unlink(path)


class ParserTests(unittest.TestCase):
    def test_example_file(self):
        s = load_settings(EXAMPLE)
        self.assertEqual([r["name"] for r in s["remotes"]],
                         ["gdrive-personal", "gdrive-business", "onedrive-legacy",
                          "dropbox-personal"])
        self.assertEqual(s["mount"]["cache"]["max_age"], "720h")
        self.assertEqual(s["mount"]["cache"]["dir"], "~/Library/Caches/SyncKit/rclone")
        self.assertEqual(s["safety"]["max_delete_percent"], 5)
        self.assertEqual(s["schedule"]["purge_time"], "03:30")
        # Parked per ADR-005: the example ships NO live offline folder.
        self.assertEqual(s["offline_folders"], [])
        self.assertEqual(s["trash"]["retention_days"], 30)

    def test_instance_shaped_fixture(self):
        s = load_text(FIXTURE_SETTINGS)
        self.assertEqual([r["name"] for r in s["remotes"]],
                         ["gdrive-trees", "gdrive-sci", "gdrive-homeaway", "gdrive-schultz"])
        self.assertEqual(s["offline_folders"], [])

    def test_defaults_merge_and_scalar_types(self):
        s = parse_settings_text('remotes:\n  - name: a\n    mount: false\n')
        self.assertEqual(s["remotes"], [{"name": "a", "mount": False}])

    def test_mount_false_excludes_remote(self):
        s = load_text('remotes:\n  - name: a\n    mount: false\n  - name: b\n')
        self.assertEqual(mountable_remotes(s), ["b"])

    def test_bad_cache_mode_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("mount:\n  cache:\n    mode: banana\n")

    # -- reviewer regression cases (2026-11-04): the parser used to
    # fail OPEN on every one of these; all must now be loud errors.

    def test_mount_off_string_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: a\n    mount: off\n")

    def test_mount_quoted_false_rejected(self):
        with self.assertRaises(SettingsError):
            load_text('remotes:\n  - name: a\n    mount: "false"\n')

    def test_typo_key_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: a\n    mout: false\n")

    def test_unknown_top_level_key_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("remotes: []\nbogus: 1\n")

    def test_empty_mount_section_is_settings_error_not_typeerror(self):
        with self.assertRaises(SettingsError):
            load_text("mount:\n")

    def test_max_age_banana_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("mount:\n  cache:\n    max_age: banana\n")

    def test_path_traversal_remote_name_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: ../../Documents\n")

    def test_absolute_path_remote_name_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: /abs/path\n")

    def test_integer_remote_name_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: 123\n")

    def test_yaml_word_remote_name_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: no\n")

    def test_duplicate_key_rejected(self):
        with self.assertRaises(SettingsError):
            load_text('mount:\n  base_dir: "~/A"\n  base_dir: "~/B"\n')

    # -- second-review regression cases (2026-11-11)

    def test_label_collision_underscore_hyphen_rejected(self):
        # a_b and a-b both map to agent label com.synckit.mount.a-b
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: a_b\n  - name: a-b\n")

    def test_case_only_collision_rejected(self):
        # Work and work are the same folder on case-insensitive APFS
        with self.assertRaises(SettingsError):
            load_text("remotes:\n  - name: Work\n  - name: work\n")

    def test_relative_base_dir_rejected(self):
        with self.assertRaises(SettingsError):
            load_text("mount:\n  base_dir: Cloud\n")

    def test_relative_cache_dir_rejected(self):
        with self.assertRaises(SettingsError):
            load_text('mount:\n  cache:\n    dir: "Library/Caches/x"\n')

    def test_cache_nested_in_base_rejected(self):
        with self.assertRaises(SettingsError):
            load_text('mount:\n  base_dir: "~/Cloud"\n  cache:\n    dir: "~/Cloud/cache"\n')


class CliTests(unittest.TestCase):
    def setUp(self):
        # realpath: macOS temp dirs live under /var, a symlink to
        # /private/var. The kit canonicalises mountpoints, so the
        # fixture must too or stub mount lines and argv assertions
        # disagree with the kit by that one symlink prefix.
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="synckit-test-"))
        self.home = os.path.join(self.tmp, "home")
        self.bindir = os.path.join(self.tmp, "bin")
        os.makedirs(self.home)
        os.makedirs(self.bindir)
        self.record = os.path.join(self.tmp, "rclone-argv.txt")
        stub = os.path.join(self.bindir, "rclone")
        with open(stub, "w") as fh:
            fh.write("#!/bin/sh\n"
                     "if [ \"$1\" = \"version\" ]; then echo \"rclone v1.71.0\"; exit 0; fi\n"
                     f"echo \"$@\" >> \"{self.record}\"\n")
        os.chmod(stub, 0o755)
        self.settings = os.path.join(self.tmp, "settings.yaml")
        with open(self.settings, "w") as fh:
            fh.write(FIXTURE_SETTINGS)
        self.env = dict(os.environ)
        self.env["PATH"] = self.bindir + os.pathsep + self.env["PATH"]
        self.env["HOME"] = self.home
        self.env["SYNCKIT_LAUNCHAGENTS_DIR"] = os.path.join(self.tmp, "LaunchAgents")
        self.env["SYNCKIT_LOG_DIR"] = os.path.join(self.tmp, "Logs")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", self.settings, *args],
            env=self.env, capture_output=True, text=True)

    def write_stub(self, name, body):
        path = os.path.join(self.bindir, name)
        with open(path, "w") as fh:
            fh.write(body)
        os.chmod(path, 0o755)
        return path

    def test_dry_run_start_prints_full_command(self):
        res = self.cli("--dry-run", "start", "gdrive-trees")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("nfsmount gdrive-trees:", res.stdout)
        self.assertIn("--vfs-cache-mode full", res.stdout)
        self.assertIn("--vfs-cache-max-age 720h", res.stdout)
        self.assertIn("--vfs-cache-max-size 20G", res.stdout)
        self.assertIn("--nfs-cache-type disk", res.stdout)
        self.assertIn("--dir-cache-time 1000h", res.stdout)
        self.assertIn("--poll-interval 15s", res.stdout)
        self.assertIn("--cache-dir", res.stdout)
        self.assertIn("SyncKit", res.stdout)
        self.assertIn("--daemon", res.stdout)
        self.assertFalse(os.path.exists(self.record))  # stub never executed

    def test_dry_run_offline_cache_start(self):
        cache_tree = os.path.join(
            self.home, "Library", "Caches", "SyncKit", "rclone",
            "vfs", "gdrive-sci")
        os.makedirs(cache_tree)
        res = self.cli("--dry-run", "offline-cache", "start", "gdrive-sci")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn(f"nfsmount {cache_tree}", res.stdout)
        self.assertIn("gdrive-sci-offline-cache", res.stdout)
        self.assertIn("--read-only", res.stdout)

    def test_dry_run_read_only_start(self):
        res = self.cli("--dry-run", "--read-only", "start", "gdrive-trees")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("--read-only", res.stdout)

    def test_real_start_invokes_stub_with_args(self):
        # The stub rclone "mounts" by writing the mount-table line a
        # real mount would produce; `start` polls for exactly that
        # line before calling the mount a success.
        state = os.path.join(self.tmp, "mount-state.txt")
        with open(state, "w") as fh:
            fh.write("")
        self.write_stub("mount", f"#!/bin/sh\ncat \"{state}\"\n")
        self.write_stub("rclone", (
            "#!/bin/sh\n"
            "if [ \"$1\" = \"version\" ]; then echo \"rclone v1.71.0\"; exit 0; fi\n"
            f"echo \"$@\" >> \"{self.record}\"\n"
            f"printf 'stubserver: on %s (nfs, tcp)\\n' \"$3\" > \"{state}\"\n"))
        res = self.cli("start", "gdrive-schultz")
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(self.record) as fh:
            argv = fh.read()
        self.assertIn("nfsmount gdrive-schultz:", argv)
        self.assertIn(os.path.join(self.home, "Cloud", "gdrive-schultz"), argv)
        # The log file is pre-created owner-only before rclone writes.
        log_file = os.path.join(self.env["SYNCKIT_LOG_DIR"],
                                "mount-gdrive-schultz.log")
        self.assertEqual(stat.S_IMODE(os.stat(log_file).st_mode), 0o600)

    def test_start_returns_when_daemon_child_holds_output(self):
        # Regression: rclone --daemon forks a long-lived child that
        # inherits stdout/stderr. If kit-mount captures those pipes,
        # subprocess.run waits for EOF until the daemon exits, so a
        # successful start never returns. The stub reproduces that
        # shape with a background sleep holding the inherited pipes.
        state = os.path.join(self.tmp, "mount-state.txt")
        with open(state, "w") as fh:
            fh.write("")
        self.write_stub("mount", f"#!/bin/sh\ncat \"{state}\"\n")
        self.write_stub("rclone", (
            "#!/bin/sh\n"
            "if [ \"$1\" = \"version\" ]; then echo \"rclone v1.71.0\"; exit 0; fi\n"
            f"echo \"$@\" >> \"{self.record}\"\n"
            f"printf 'stubserver: on %s (nfs, tcp)\\n' \"$3\" > \"{state}\"\n"
            "(sleep 30) &\n"
            "exit 0\n"))
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", self.settings,
             "start", "gdrive-sci"],
            env=self.env, capture_output=True, text=True, timeout=15)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_start_mountpoint_listing_timeout_names_recovery(self):
        # The pre-start safety listing only runs when the mountpoint
        # is not in the mount table. If that listing wedges, the
        # error must name the actual remote and recovery command,
        # not a generic <remote> placeholder.
        os.makedirs(os.path.join(self.tmp, "home", "Cloud", "gdrive-sci"))
        self.write_stub("ls", "#!/bin/sh\nsleep 2\n")
        env = dict(self.env, SYNCKIT_PROBE_TIMEOUT="0.2",
                   SYNCKIT_MOUNT_WAIT="0.2")
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", self.settings,
             "start", "gdrive-sci"],
            env=env, capture_output=True, text=True, timeout=15)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("kit-mount stop gdrive-sci --force", res.stderr)

    def test_start_fails_if_mount_never_appears(self):
        # rclone exits 0 (the --daemon spawn succeeded) but no mount
        # ever shows up in the table: start must NOT report success.
        env = dict(self.env)
        env["SYNCKIT_MOUNT_WAIT"] = "1"
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", self.settings,
             "start", "gdrive-sci"],
            env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 2)
        self.assertIn("did not appear", res.stderr)

    def test_start_failure_is_clean_error_not_traceback(self):
        self.write_stub("rclone", (
            "#!/bin/sh\n"
            "if [ \"$1\" = \"version\" ]; then echo \"rclone v1.71.0\"; exit 0; fi\n"
            "exit 3\n"))
        res = self.cli("start", "gdrive-sci")
        self.assertEqual(res.returncode, 2)
        self.assertIn("rclone exited 3", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_refuses_to_mount_over_nonempty_dir(self):
        mp = os.path.join(self.home, "Cloud", "gdrive-sci")
        os.makedirs(mp)
        with open(os.path.join(mp, "important.txt"), "w") as fh:
            fh.write("do not hide me")
        res = self.cli("start", "gdrive-sci")
        self.assertEqual(res.returncode, 2)
        self.assertIn("refusing to mount over non-empty", res.stderr)

    def test_agents_write_valid_plists(self):
        res = self.cli("agents", "write")
        self.assertEqual(res.returncode, 0, res.stderr)
        path = os.path.join(self.env["SYNCKIT_LAUNCHAGENTS_DIR"],
                            "com.synckit.mount.gdrive-trees.plist")
        with open(path, "rb") as fh:
            plist = plistlib.load(fh)
        self.assertEqual(plist["Label"], "com.synckit.mount.gdrive-trees")
        args = plist["ProgramArguments"]
        self.assertTrue(args[1].endswith("kit-mount"))
        # serve carries rclone's ABSOLUTE path, resolved here where
        # PATH is complete — under launchd, PATH is not (regression:
        # the agent used to crash-loop with "rclone not found").
        self.assertEqual(args[2:4], ["serve", "gdrive-trees"])
        self.assertEqual(args[4], "--rclone")
        self.assertTrue(os.path.isabs(args[5]) and args[5].endswith("rclone"))
        self.assertNotIn("--daemon", args)  # launchd supervises the foreground process
        self.assertTrue(plist["KeepAlive"])
        self.assertEqual(plist["ExitTimeOut"], 60)
        self.assertEqual(plist["EnvironmentVariables"]["RCLONE_PASSWORD_COMMAND"],
                         DEFAULT_PW_CMD)
        self.assertIn("/opt/homebrew/bin",
                      plist["EnvironmentVariables"]["PATH"])
        # Plists and logs are owner-only; the log dir is private too.
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        log_file = os.path.join(self.env["SYNCKIT_LOG_DIR"],
                                "mount-gdrive-trees.log")
        self.assertEqual(stat.S_IMODE(os.stat(log_file).st_mode), 0o600)
        self.assertEqual(
            stat.S_IMODE(os.stat(self.env["SYNCKIT_LOG_DIR"]).st_mode), 0o700)
        # The agent path prepares mountpoints just like `start` does.
        self.assertTrue(os.path.isdir(os.path.join(self.home, "Cloud", "gdrive-trees")))

    def test_agents_write_refuses_nonempty_mountpoint(self):
        mp = os.path.join(self.home, "Cloud", "gdrive-sci")
        os.makedirs(mp)
        with open(os.path.join(mp, "important.txt"), "w") as fh:
            fh.write("do not hide me")
        res = self.cli("agents", "write", "gdrive-sci")
        self.assertEqual(res.returncode, 2)
        self.assertIn("refusing to mount over non-empty", res.stderr)
        plist = os.path.join(self.env["SYNCKIT_LAUNCHAGENTS_DIR"],
                             "com.synckit.mount.gdrive-sci.plist")
        self.assertFalse(os.path.exists(plist))

    def test_agents_refuse_nonstandard_password_command(self):
        env = dict(self.env)
        env["RCLONE_PASSWORD_COMMAND"] = "echo hunter2"
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", self.settings,
             "agents", "write", "gdrive-trees"],
            env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 2)
        self.assertIn("non-standard", res.stderr)
        plist = os.path.join(self.env["SYNCKIT_LAUNCHAGENTS_DIR"],
                             "com.synckit.mount.gdrive-trees.plist")
        self.assertFalse(os.path.exists(plist))

    def _fake_mount(self, remote):
        """Install mount/umount stubs presenting a fake live mount."""
        mp = os.path.join(self.home, "Cloud", remote)
        os.makedirs(mp, exist_ok=True)
        state = os.path.join(self.tmp, "mount-state.txt")
        with open(state, "w") as fh:
            fh.write(f"stubserver: on {mp} (nfs, tcp)\n")
        self.write_stub("mount", f"#!/bin/sh\ncat \"{state}\"\n")
        return mp, state

    def test_stop_force_fallback(self):
        mp, state = self._fake_mount("gdrive-sci")
        unmount_record = os.path.join(self.tmp, "umount-argv.txt")
        self.write_stub("umount", (
            "#!/bin/sh\n"
            f"echo \"$@\" >> \"{unmount_record}\"\n"
            "if [ \"$1\" = \"-f\" ]; then\n"
            f"  : > \"{state}\"\n"
            "  exit 0\n"
            "fi\n"
            "exit 1\n"))
        self.write_stub("diskutil", "#!/bin/sh\nexit 1\n")
        res = self.cli("stop", "gdrive-sci", "--force")
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(unmount_record) as fh:
            calls = fh.read()
        self.assertIn(f"-f {mp}", calls)

    def test_stop_force_attempts_unlisted_stale_mountpoint(self):
        # Regression from ns-4: start reported a wedged mountpoint
        # listing and told the owner to stop --force, but stop saw
        # the path absent from the mount table and did nothing.
        mp = os.path.join(self.home, "Cloud", "gdrive-sci")
        os.makedirs(mp)
        unmount_record = os.path.join(self.tmp, "umount-argv.txt")
        self.write_stub("umount", (
            "#!/bin/sh\n"
            f"echo \"$@\" >> \"{unmount_record}\"\n"
            "if [ \"$1\" = \"-f\" ]; then exit 0; fi\n"
            "exit 1\n"))
        self.write_stub("diskutil", "#!/bin/sh\nexit 1\n")
        res = self.cli("stop", "gdrive-sci", "--force")
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(unmount_record) as fh:
            calls = fh.read()
        self.assertIn(f"-f {mp}", calls)
        self.assertIn("force-unmount", res.stdout)

    def test_stop_force_unmount_commands_time_out(self):
        # Kill-and-recover drill finding: serve can wedge forever if
        # umount/diskutil hangs on a stale NFS mount. Every unmount
        # escalation step must be time-bounded.
        import time
        self._fake_mount("gdrive-sci")
        self.write_stub("umount", "#!/bin/sh\nsleep 2\nexit 1\n")
        self.write_stub("diskutil", "#!/bin/sh\nsleep 2\nexit 1\n")
        env = dict(self.env, SYNCKIT_UNMOUNT_TIMEOUT="0.2")
        started = time.monotonic()
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", self.settings,
             "stop", "gdrive-sci", "--force"],
            env=env, capture_output=True, text=True, timeout=15)
        elapsed = time.monotonic() - started
        self.assertNotEqual(res.returncode, 0)
        self.assertLess(elapsed, 1.5)

    def test_serve_recovers_stale_mount(self):
        mp, state = self._fake_mount("gdrive-sci")
        unmount_record = os.path.join(self.tmp, "umount-argv.txt")
        self.write_stub("umount", (
            "#!/bin/sh\n"
            f"echo \"$@\" >> \"{unmount_record}\"\n"
            "if [ \"$1\" = \"-f\" ]; then\n"
            f"  : > \"{state}\"\n"
            "  exit 0\n"
            "fi\n"
            "exit 1\n"))
        self.write_stub("diskutil", "#!/bin/sh\nexit 1\n")
        # While the fake mount is in the table, listings of the
        # mountpoint fail (dead server); afterwards, real ls answers.
        self.write_stub("ls", (
            "#!/bin/sh\n"
            f"if [ -s \"{state}\" ]; then\n"
            "  for a in \"$@\"; do\n"
            f"    if [ \"$a\" = \"{mp}\" ]; then exit 1; fi\n"
            "  done\n"
            "fi\n"
            "exec /bin/ls \"$@\"\n"))
        res = self.cli("serve", "gdrive-sci")
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(unmount_record) as fh:
            self.assertIn(f"-f {mp}", fh.read())
        with open(self.record) as fh:
            argv = fh.read()
        self.assertIn("nfsmount gdrive-sci:", argv)
        self.assertIn("--nfs-cache-type disk", argv)

    def test_serve_with_rclone_arg_under_launchd_path(self):
        # Simulate launchd: PATH without the stub bin dir (where the
        # stub rclone lives). serve must still find rclone via the
        # absolute --rclone argument baked into the plist.
        stub_rclone = os.path.join(self.bindir, "rclone")
        env = dict(self.env)
        env["PATH"] = "/usr/bin:/bin"
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", self.settings,
             "serve", "gdrive-sci", "--rclone", stub_rclone],
            env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(self.record) as fh:
            self.assertIn("nfsmount gdrive-sci:", fh.read())

    def test_serve_probe_survives_hanging_ls(self):
        # The stale-mount probe's `ls` hangs in a way killing it
        # cannot fix: the stub spawns a background sleep that keeps
        # the listing's output pipe open after the stub itself is
        # killed, so a kill-and-wait probe would block ~30s. The
        # daemon-thread probe must abandon it (~7s) and still
        # recover the mount.
        import time
        mp, state = self._fake_mount("gdrive-sci")
        unmount_record = os.path.join(self.tmp, "umount-argv.txt")
        self.write_stub("umount", (
            "#!/bin/sh\n"
            f"echo \"$@\" >> \"{unmount_record}\"\n"
            "if [ \"$1\" = \"-f\" ]; then\n"
            f"  : > \"{state}\"\n"
            "  exit 0\n"
            "fi\n"
            "exit 1\n"))
        self.write_stub("diskutil", "#!/bin/sh\nexit 1\n")
        self.write_stub("ls", (
            "#!/bin/sh\n"
            f"if [ -s \"{state}\" ]; then\n"
            "  for a in \"$@\"; do\n"
            f"    if [ \"$a\" = \"{mp}\" ]; then (sleep 30) & sleep 30; fi\n"
            "  done\n"
            "fi\n"
            "exec /bin/ls \"$@\"\n"))
        started = time.monotonic()
        res = self.cli("serve", "gdrive-sci")
        elapsed = time.monotonic() - started
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertLess(elapsed, 25,
                        "probe wedged on the hanging ls instead of abandoning it")
        with open(self.record) as fh:
            self.assertIn("nfsmount gdrive-sci:", fh.read())

    def test_status_mountpoint_with_paren_in_base(self):
        # A base folder containing " (" must still be recognised as
        # mounted (exact-match check, not blind line parsing).
        settings2 = os.path.join(self.tmp, "settings-paren.yaml")
        with open(settings2, "w") as fh:
            fh.write(FIXTURE_SETTINGS.replace(
                'base_dir: "~/Cloud"', 'base_dir: "~/Cloud (old)"'))
        mp = os.path.join(self.home, "Cloud (old)", "gdrive-sci")
        os.makedirs(mp, exist_ok=True)
        state = os.path.join(self.tmp, "mount-state.txt")
        with open(state, "w") as fh:
            fh.write(f"stubserver: on {mp} (nfs, tcp)\n")
        self.write_stub("mount", f"#!/bin/sh\ncat \"{state}\"\n")
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", settings2,
             "status", "gdrive-sci"],
            env=self.env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("MOUNTED", res.stdout)

    def test_old_rclone_rejected_at_start(self):
        self.write_stub("rclone", (
            "#!/bin/sh\n"
            "if [ \"$1\" = \"version\" ]; then echo \"rclone v1.65.0\"; exit 0; fi\n"
            f"echo \"$@\" >> \"{self.record}\"\n"))
        res = self.cli("start", "gdrive-sci")
        self.assertEqual(res.returncode, 2)
        self.assertIn("too old", res.stderr)
        self.assertIn("1.68", res.stderr)
        self.assertFalse(os.path.exists(self.record))  # mount never attempted

    def test_old_rclone_rejected_at_agents_write(self):
        self.write_stub("rclone", (
            "#!/bin/sh\n"
            "if [ \"$1\" = \"version\" ]; then echo \"rclone v1.65.0\"; exit 0; fi\n"
            f"echo \"$@\" >> \"{self.record}\"\n"))
        res = self.cli("agents", "write", "gdrive-trees")
        self.assertEqual(res.returncode, 2)
        self.assertIn("too old", res.stderr)
        plist = os.path.join(self.env["SYNCKIT_LAUNCHAGENTS_DIR"],
                             "com.synckit.mount.gdrive-trees.plist")
        self.assertFalse(os.path.exists(plist))

    def test_status_mountpoint_case_variant(self):
        # macOS APFS is usually case-insensitive: settings may say
        # ~/Cloud while the mount table reports the on-disk folder
        # case, ~/cloud. That is the same mountpoint, not unmounted.
        mp = os.path.join(self.home, "Cloud", "gdrive-sci")
        variant = os.path.join(self.home, "cloud", "gdrive-sci")
        self.write_stub(
            "mount",
            f"#!/bin/sh\necho 'localhost:/ on {variant} (nfs, tcp)'\n")
        res = self.cli("status")
        self.assertEqual(res.returncode, 0, res.stderr)
        sci = [line for line in res.stdout.splitlines()
               if "gdrive-sci" in line][0]
        self.assertIn("MOUNTED", sci)
        self.assertIn(mp, sci)

    def test_status_with_symlinked_base_dir(self):
        # base_dir reaches the mountpoint through a symlink; the
        # kernel records the RESOLVED path in the mount table, and
        # status must agree (realpath in mountpoint_for).
        real = os.path.join(self.home, "RealCloud")
        os.makedirs(real)
        os.symlink(real, os.path.join(self.home, "LinkCloud"))
        settings2 = os.path.join(self.tmp, "settings-link.yaml")
        with open(settings2, "w") as fh:
            fh.write(FIXTURE_SETTINGS.replace(
                'base_dir: "~/Cloud"', 'base_dir: "~/LinkCloud"'))
        mp = os.path.join(real, "gdrive-sci")
        state = os.path.join(self.tmp, "mount-state.txt")
        with open(state, "w") as fh:
            fh.write(f"stubserver: on {mp} (nfs, tcp)\n")
        self.write_stub("mount", f"#!/bin/sh\ncat \"{state}\"\n")
        res = subprocess.run(
            [sys.executable, KIT_MOUNT, "--settings", settings2,
             "status", "gdrive-sci"],
            env=self.env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("MOUNTED", res.stdout)

    def test_status_runs_and_reports(self):
        self.write_stub("rclone", (
            "#!/bin/sh\n"
            "if [ \"$1\" = \"about\" ]; then "
            "echo '{\"total\": 10737418240, \"used\": 9663676416}'; exit 0; fi\n"
            "exit 0\n"))
        res = self.cli("status")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("not mounted", res.stdout)
        self.assertIn("gdrive-homeaway", res.stdout)
        self.assertIn("quota: 9.0 GiB/10.0 GiB (90%) ⚠", res.stdout)

    def test_status_shows_last_error_from_log(self):
        log_dir = self.env["SYNCKIT_LOG_DIR"]
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "mount-gdrive-sci.log"), "w") as fh:
            fh.write("2026-12-30 serving mount\n"
                     "ERROR: storageQuota exceeded for sci\n")
        res = self.cli("status", "--no-quota")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("last error:", res.stdout)
        self.assertIn("storageQuota exceeded", res.stdout)

    def test_unknown_remote_rejected(self):
        res = self.cli("start", "gdrive-nope")
        self.assertEqual(res.returncode, 2)
        self.assertIn("not configured", res.stderr)

    def test_kit_config_outputs_json(self):
        res = subprocess.run([sys.executable, KIT_CONFIG, "--settings", self.settings],
                             env=self.env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["safety"]["max_delete_percent"], 5)


class NotifyTests(unittest.TestCase):
    def load_kit_mount(self):
        spec = importlib.util.spec_from_loader(
            "kit_mount", loader=None)
        with open(KIT_MOUNT) as fh:
            code = fh.read()
        module = importlib.util.module_from_spec(spec)
        module.__file__ = KIT_MOUNT
        exec(compile(code, KIT_MOUNT, "exec"), module.__dict__)
        return module

    def test_macos_notifications_setting_gates_notify_user(self):
        kit_mount = self.load_kit_mount()
        for enabled, expected_calls in ((False, 0), (True, 1)):
            settings = {"notify": {"macos_notifications": enabled}}
            with mock.patch.object(kit_mount.sys, "platform", "darwin"), \
                    mock.patch.dict(os.environ, {}, clear=False), \
                    mock.patch.object(kit_mount.subprocess, "run") as run:
                os.environ.pop("SYNCKIT_NO_NOTIFY", None)
                kit_mount.notify_user(settings, "gdrive-trees", "quota")
            self.assertEqual(run.call_count, expected_calls)


    def test_classify_google_401_as_auth(self):
        kit_mount = self.load_kit_mount()
        self.assertEqual(kit_mount.classify_error(
            "googleapi: Error 401: Invalid Credentials, authError"),
            "auth")

    def test_classify_drive_storage_quota_as_quota(self):
        kit_mount = self.load_kit_mount()
        for text in (
                "googleapi: Error 403: The user's Drive storage "
                "quota has been exceeded., storageQuotaExceeded",
                "storageQuotaExceeded"):
            self.assertEqual(kit_mount.classify_error(text), "quota")

    def test_tail_lines_reads_oldest_line_in_full(self):
        kit_mount = self.load_kit_mount()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mount.log")
            with open(path, "w") as fh:
                fh.write("ERROR: " + "x" * 44 + "\n")
                for _ in range(199):
                    fh.write("f" * 40 + "\n")
            lines = kit_mount._tail_lines(path)
            self.assertEqual(len(lines), 200)
            self.assertTrue(lines[0].startswith("ERROR: "))

    def test_cached_poll_success_resets_dedup_timeout_does_not(self):
        kit_mount = self.load_kit_mount()
        for check, expected in (((True, None, ""), 1),
                                ((False, "timeout", ""), 0)):
            calls = []
            child = mock.Mock()
            child.poll.return_value = None
            with tempfile.TemporaryDirectory() as tmp, \
                    mock.patch.object(kit_mount, "cache_tree_for",
                                      return_value=tmp), \
                    mock.patch.object(kit_mount, "prepare_mountpoint"), \
                    mock.patch.object(kit_mount, "offline_cache_args",
                                      return_value=["stub"]), \
                    mock.patch.object(kit_mount.subprocess, "Popen",
                                      return_value=child), \
                    mock.patch.object(kit_mount, "_wait_healthy",
                                      return_value=True), \
                    mock.patch.object(kit_mount, "_remote_check",
                                      return_value=check), \
                    mock.patch.object(kit_mount, "_stop_child"), \
                    mock.patch.dict(os.environ,
                                    {"SYNCKIT_OFFLINE_POLL": "0"}):
                self.assertTrue(kit_mount._serve_offline_cache(
                    {}, "gdrive-trees", "/tmp/mp",
                    on_reachable=lambda: calls.append(1)))
            self.assertEqual(len(calls), expected)

    def test_last_error_ignores_remote_name(self):
        kit_mount = self.load_kit_mount()
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "mount-error-backup.log"),
                      "w") as fh:
                fh.write("error-backup: serving mount at /tmp/x\n")
            with mock.patch.dict(
                    os.environ, {"SYNCKIT_LOG_DIR": tmp}):
                self.assertEqual(
                    kit_mount.last_error_for("error-backup"), "")
                with open(os.path.join(
                        tmp, "mount-error-backup.log"), "a") as fh:
                    fh.write("error-backup: remote not reachable "
                             "at startup (transient): boom\n")
                self.assertIn(
                    "not reachable",
                    kit_mount.last_error_for("error-backup"))


class MenubarPluginTests(unittest.TestCase):
    PLUGIN = os.path.join(KIT, "menubar", "easymount.1m.sh")

    def run_plugin(self, status_body, *args):
        """Run the plugin against a fake kit in a path containing a
        space; status_body is the fake kit-mount's shell body."""
        tmp = tempfile.mkdtemp()
        kit = os.path.join(tmp, "kit with space")
        os.makedirs(os.path.join(kit, "bin"))
        fake = os.path.join(kit, "bin", "kit-mount")
        with open(fake, "w") as fh:
            fh.write("#!/bin/sh\n" + status_body)
        os.chmod(fake, 0o755)
        env = dict(os.environ, EASYMOUNT_KIT=kit)
        res = subprocess.run(["sh", self.PLUGIN, *args], env=env,
                             capture_output=True, text=True)
        return res, kit

    def test_healthy_status_uses_configured_mountpoint(self):
        res, kit = self.run_plugin(
            "echo '        gdrive  MOUNTED      agent: yes  "
            "cache: 1G      quota: 1G/2G (50%)       /Volumes/Drives/gdrive'\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("EasyMount ✓", res.stdout)
        # Open folder targets the mountpoint status reported, not a
        # reconstructed ~/Cloud path.
        self.assertIn('param1="/Volumes/Drives/gdrive"', res.stdout)
        self.assertNotIn("Cloud/gdrive", res.stdout)
        # Executable paths are quoted (kit path contains a space).
        self.assertIn(f'shell="{kit}/bin/kit-mount"', res.stdout)

    def test_pipe_in_mountpoint_does_not_break_menu_label(self):
        res, _ = self.run_plugin(
            "echo '        gdrive  MOUNTED      agent: yes  "
            "cache: 1G      quota: 1G/2G (50%)       "
            "/Volumes/Team|Shared/gdrive'\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        # Label shows a display-safe substitute; the only "|" on the
        # row is xbar's parameter delimiter.
        row = [ln for ln in res.stdout.splitlines()
               if "Team" in ln and "font=Menlo" in ln][0]
        self.assertIn("/Volumes/Team¦Shared/gdrive", row)
        self.assertEqual(row.count("|"), 1)
        # Open folder still targets the real mountpoint, pipe intact.
        self.assertIn('param1="/Volumes/Team|Shared/gdrive"', res.stdout)

    def test_last_error_line_gets_no_drive_actions(self):
        # kit-mount prints a "last error: ..." diagnostic under an
        # unmounted drive; it is not a drive named "last", even
        # when the error text contains a " /path".
        res, _ = self.run_plugin(
            "echo '        gdrive  not mounted  agent: no   "
            "cache: 1G      quota: 1G/2G (50%)       /Volumes/Drives/gdrive'\n"
            "echo '                  last error: cannot reach /Volumes/Drives'\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("last error: cannot reach", res.stdout)
        self.assertEqual(res.stdout.count("--Remount"), 1)
        self.assertEqual(res.stdout.count("--Disconnect"), 1)
        self.assertEqual(res.stdout.count("--Open folder"), 1)
        self.assertNotIn('param3="last"', res.stdout)

    def test_remote_named_last_keeps_its_actions(self):
        res, _ = self.run_plugin(
            "echo '            last  not mounted  agent: no   "
            "cache: 1G      quota: 1G/2G (50%)       /Volumes/Drives/last'\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn('param3="last"', res.stdout)
        self.assertIn("--Remount", res.stdout)
        self.assertIn("--Disconnect", res.stdout)

    def test_failed_status_shows_warning_without_actions(self):
        res, _ = self.run_plugin(
            "echo 'kit-mount: settings.yaml not found' >&2\nexit 2\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("EasyMount ⚠", res.stdout)
        self.assertNotIn("EasyMount ✓", res.stdout)
        self.assertIn("settings.yaml not found", res.stdout)
        self.assertNotIn("--Disconnect", res.stdout)
        self.assertNotIn("--Remount", res.stdout)

    def test_disconnect_unloads_agent_before_stopping(self):
        tmp = tempfile.mkdtemp()
        log = os.path.join(tmp, "calls.log")
        fake = os.path.join(tmp, "kit-mount")
        with open(fake, "w") as fh:
            fh.write(f'#!/bin/sh\necho "$@" >> "{log}"\n')
        os.chmod(fake, 0o755)
        res = subprocess.run(
            ["sh", self.PLUGIN, "disconnect", fake, "gdrive"],
            capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(log) as fh:
            self.assertEqual(fh.read().splitlines(),
                             ["agents unload gdrive", "stop gdrive"])


class InstallShTests(unittest.TestCase):
    def test_install_sh_fails_loudly(self):
        res = subprocess.run(["sh", INSTALL_SH], capture_output=True, text=True)
        self.assertEqual(res.returncode, 1)
        self.assertIn("not implemented", res.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
