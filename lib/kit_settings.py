"""kit_settings — loader for the Sync Kit settings file.

Stdlib-only parser for the restricted YAML subset the kit's settings
files use: nested mappings by indentation, lists of mappings,
quoted/plain scalars, ints, bools, inline comments, and the inline
empty list `[]`. The schema is the kit's own (see
config/settings.example.yaml), so the subset is bounded by design —
this is deliberately NOT a general YAML implementation.

Every value the kit consumes passes through load_settings(), which
merges the file over DEFAULTS and validates the pieces the runtime
depends on. Paths with ~ are expanded at access time by callers
(expand()), never in the file itself.
"""

from __future__ import annotations

import copy
import os
import re

DEFAULTS = {
    "remotes": [],
    "mount": {
        "base_dir": "~/Cloud",
        "dir_cache_time": "1000h",
        "poll_interval": "15s",
        "offline_cache_fallback": True,
        "cache": {"mode": "full", "max_age": "720h", "max_size": "20G",
                  "dir": "~/Library/Caches/SyncKit/rclone"},
    },
    "offline_folders": [],
    "safety": {
        "max_delete_percent": 5,
        "check_access": True,
        "recover": True,
        "resilient": True,
        "conflict_resolve": "newer",
        "conflict_suffix": ".conflict-{timestamp}",
    },
    "trash": {
        "local_dir": "~/.local/share/synckit/trash",
        "remote_suffix": ".sync-trash",
        "retention_days": 30,
    },
    "schedule": {"sync_interval_minutes": 15, "purge_time": "03:30", "doctor_time": "08:00"},
    "notify": {"macos_notifications": True},
}


class SettingsError(Exception):
    pass


# ---------------------------------------------------------------- parser

def _strip_comment(line: str) -> str:
    in_s = in_d = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == "#" and not in_s and not in_d:
            if i == 0 or line[i - 1] in " \t":
                return line[:i]
    return line


def _scalar(text: str):
    text = text.strip()
    if text == "[]":
        return []
    if text == "{}":
        return {}
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    low = text.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    return text


_KEY_RE = re.compile(r"^([^:]+):(\s+(.*))?$")


def _parse_block(lines, i, indent):
    """Parse the block starting at lines[i] with the given indent.
    Returns (value, next_i). lines = list of (indent, content)."""
    if i >= len(lines):
        return None, i
    ind, content = lines[i]
    if ind < indent:
        return None, i
    if content.startswith("- ") or content == "-":
        return _parse_list(lines, i, indent)
    return _parse_map(lines, i, indent)


def _parse_list(lines, i, indent):
    items = []
    while i < len(lines):
        ind, content = lines[i]
        if ind != indent or not (content.startswith("- ") or content == "-"):
            break
        rest = content[1:].strip()
        if rest == "":
            val, i = _parse_block(lines, i + 1, indent + 1)
            items.append(val)
            continue
        m = _KEY_RE.match(rest)
        if m and not rest.startswith(("'", '"')):
            # inline first key of a mapping item; rewrite this line as a
            # mapping line at a virtual deeper indent and parse the map.
            lines[i] = (indent + 2, rest)
            val, i = _parse_map(lines, i, indent + 2)
            items.append(val)
        else:
            items.append(_scalar(rest))
            i += 1
    return items, i


def _parse_map(lines, i, indent):
    out = {}
    while i < len(lines):
        ind, content = lines[i]
        if ind != indent or content.startswith("- "):
            break
        m = _KEY_RE.match(content)
        if not m:
            raise SettingsError(f"cannot parse settings line: {content!r}")
        key = m.group(1).strip()
        if key in out:
            raise SettingsError(f"duplicate settings key: {key!r}")
        raw = m.group(3)
        if raw is None or raw.strip() == "":
            # value is a nested block (or null)
            if i + 1 < len(lines) and lines[i + 1][0] > indent:
                val, i = _parse_block(lines, i + 1, lines[i + 1][0])
            else:
                val, i = None, i + 1
            out[key] = val
        else:
            out[key] = _scalar(raw)
            i += 1
    return out, i


def parse_settings_text(text: str) -> dict:
    lines = []
    for raw in text.splitlines():
        stripped = _strip_comment(raw).rstrip()
        if not stripped.strip():
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        lines.append((indent, stripped.strip()))
    if not lines:
        return {}
    value, next_i = _parse_block(lines, 0, lines[0][0])
    if next_i != len(lines):
        raise SettingsError(f"trailing unparsed settings content at entry {next_i}: {lines[next_i]!r}")
    if not isinstance(value, dict):
        raise SettingsError("settings file must be a mapping at the top level")
    return value


# ---------------------------------------------------------------- loading

def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_settings(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            parsed = parse_settings_text(fh.read())
    except FileNotFoundError:
        raise SettingsError(f"settings file not found: {path}")
    merged = _deep_merge(DEFAULTS, parsed)
    _validate(merged, path)
    return merged


_REMOTE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_DURATION_RE = re.compile(r"^(?:\d+(?:\.\d+)?(?:ms|s|m|h|d|w|M|y))+$")
_SIZE_RE = re.compile(r"^\d+(?:\.\d+)?[KMGT]B?$", re.IGNORECASE)
_CLOCK_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

_TOP_KEYS = {"remotes", "mount", "offline_folders", "safety", "trash", "schedule", "notify"}
_REMOTE_KEYS = {"name", "mount"}
_MOUNT_KEYS = {"base_dir", "dir_cache_time", "poll_interval",
               "offline_cache_fallback", "cache"}
_CACHE_KEYS = {"mode", "max_age", "max_size", "dir"}
_OFFLINE_KEYS = {"local", "remote", "max_delete_percent", "sync_trash"}
_SAFETY_KEYS = {"max_delete_percent", "check_access", "recover", "resilient",
                "conflict_resolve", "conflict_suffix"}
_TRASH_KEYS = {"local_dir", "remote_suffix", "retention_days"}
_SCHEDULE_KEYS = {"sync_interval_minutes", "purge_time", "doctor_time"}
_NOTIFY_KEYS = {"macos_notifications"}


def _fail(path, msg):
    raise SettingsError(f"{path}: {msg}")


def _check_keys(obj, allowed, path, where):
    if not isinstance(obj, dict):
        _fail(path, f"'{where}' must be a mapping")
    unknown = sorted(set(obj) - allowed)
    if unknown:
        _fail(path, f"unknown key(s) in '{where}': {', '.join(unknown)} "
                    f"(allowed: {', '.join(sorted(allowed))}) — a typo here must "
                    "not be silently ignored")


def _require_bool(value, path, where):
    if type(value) is not bool:
        _fail(path, f"'{where}' must be a real boolean (true/false), got {value!r}")


def _require_string(value, path, where):
    if not isinstance(value, str) or not value.strip():
        _fail(path, f"'{where}' must be a non-empty string, got {value!r}")


def _require_percent(value, path, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not (0 <= value <= 100):
        _fail(path, f"'{where}' must be a number in [0, 100], got {value!r}")


def _label_key(name: str) -> str:
    """The launchd-label key a remote name maps to, mirroring
    kit-mount's label_for(): every character outside [A-Za-z0-9.-]
    folds to '-', then casefold. Two names with the same key would
    generate the same agent label (one plist overwriting the other)
    and, case-insensitively, the same mountpoint folder on a
    default (case-insensitive) APFS volume."""
    safe = "".join(c if (c.isalnum() or c in "-.") else "-" for c in name)
    return safe.casefold()


def _expanded_absolute(value, path, where):
    """Expand ~ and require an absolute path. A relative path would
    resolve against the working directory of whoever runs the kit —
    for a launchd agent that is /, i.e. the wrong place entirely."""
    expanded = os.path.expanduser(value)
    if not os.path.isabs(expanded):
        _fail(path, f"'{where}' must be an absolute path after ~ expansion "
                    f"(got {value!r} -> {expanded!r}); a relative path would "
                    "resolve against the caller's working directory, which "
                    "for a launchd agent is /")
    return os.path.normpath(expanded)


def _is_within(child: str, parent: str) -> bool:
    child_cf = os.path.normpath(child).casefold()
    parent_cf = os.path.normpath(parent).casefold()
    return child_cf == parent_cf or child_cf.startswith(parent_cf + os.sep)


def _validate(s: dict, path: str) -> None:
    _check_keys(s, _TOP_KEYS, path, "settings")

    if not isinstance(s.get("remotes"), list):
        _fail(path, "'remotes' must be a list")
    seen = set()
    seen_labels = {}
    for r in s["remotes"]:
        _check_keys(r, _REMOTE_KEYS, path, "remote")
        name = r.get("name")
        if not isinstance(name, str):
            _fail(path, f"every remote 'name' must be a quoted string, got {name!r} "
                        "(unquoted numbers/words like 123 or no are not names)")
        if not _REMOTE_NAME_RE.fullmatch(name) or name in (".", ".."):
            _fail(path, f"remote name {name!r} is not safe: use letters, digits, "
                        "'-', '_' or '.', starting with a letter or digit; no "
                        "spaces, slashes or path traversal")
        if name in seen:
            _fail(path, f"duplicate remote name {name!r}")
        seen.add(name)
        label_key = _label_key(name)
        if label_key in seen_labels:
            other = seen_labels[label_key]
            _fail(path, f"remote names {other!r} and {name!r} collide: they map "
                        "to the same launchd agent label and (on a "
                        "case-insensitive volume) the same mountpoint folder — "
                        "one agent would silently overwrite the other. Rename "
                        "one so the names differ by more than case, '_' vs "
                        "'-', or punctuation")
        seen_labels[label_key] = name
        r.setdefault("mount", True)
        _require_bool(r["mount"], path, f"mount (remote {name})")

    _check_keys(s["mount"], _MOUNT_KEYS, path, "mount")
    _require_string(s["mount"]["base_dir"], path, "mount.base_dir")
    base_expanded = _expanded_absolute(s["mount"]["base_dir"], path, "mount.base_dir")
    for key in ("dir_cache_time", "poll_interval"):
        value = s["mount"][key]
        if not isinstance(value, str) or not _DURATION_RE.fullmatch(value):
            _fail(path, f"mount.{key} must be an rclone duration like "
                        f"'1000h' or '15s', got {value!r}")
    _require_bool(s["mount"]["offline_cache_fallback"], path,
                  "mount.offline_cache_fallback")
    cache = s["mount"]["cache"]
    _check_keys(cache, _CACHE_KEYS, path, "mount.cache")
    if cache["mode"] not in ("full", "writes", "minimal", "off"):
        _fail(path, "mount.cache.mode must be full|writes|minimal|off")
    if not isinstance(cache["max_age"], str) or not _DURATION_RE.fullmatch(cache["max_age"]):
        _fail(path, f"mount.cache.max_age must be an rclone duration like '720h' "
                    f"or '30d', got {cache['max_age']!r}")
    if not isinstance(cache["max_size"], str) or not _SIZE_RE.fullmatch(cache["max_size"]):
        _fail(path, f"mount.cache.max_size must be a size like '20G', got {cache['max_size']!r}")
    _require_string(cache["dir"], path, "mount.cache.dir")
    cache_expanded = _expanded_absolute(cache["dir"], path, "mount.cache.dir")
    if _is_within(cache_expanded, base_expanded):
        _fail(path, "mount.cache.dir must not be inside mount.base_dir: the "
                    "cache would live inside one of the mounts it serves and "
                    "recurse into itself. Put the cache outside the mount "
                    "tree (the default is ~/Library/Caches/SyncKit/rclone)")

    if not isinstance(s["offline_folders"], list):
        _fail(path, "'offline_folders' must be a list")
    for folder in s["offline_folders"]:
        _check_keys(folder, _OFFLINE_KEYS, path, "offline_folders entry")
        _require_string(folder.get("local"), path, "offline_folders 'local'")
        remote = folder.get("remote")
        _require_string(remote, path, "offline_folders 'remote'")
        remote_name, sep, _rest = remote.partition(":")
        if not sep or not _REMOTE_NAME_RE.fullmatch(remote_name):
            _fail(path, f"offline_folders 'remote' must look like '<remote>:<path>', got {remote!r}")
        if "max_delete_percent" in folder:
            _require_percent(folder["max_delete_percent"], path, "offline_folders 'max_delete_percent'")
        if "sync_trash" in folder:
            _require_string(folder["sync_trash"], path, "offline_folders 'sync_trash'")

    safety = s["safety"]
    _check_keys(safety, _SAFETY_KEYS, path, "safety")
    _require_percent(safety["max_delete_percent"], path, "safety.max_delete_percent")
    for key in ("check_access", "recover", "resilient"):
        _require_bool(safety[key], path, f"safety.{key}")
    if safety["conflict_resolve"] not in ("newer", "older", "rename", "none"):
        _fail(path, "safety.conflict_resolve must be newer|older|rename|none")
    _require_string(safety["conflict_suffix"], path, "safety.conflict_suffix")

    trash = s["trash"]
    _check_keys(trash, _TRASH_KEYS, path, "trash")
    _require_string(trash["local_dir"], path, "trash.local_dir")
    _require_string(trash["remote_suffix"], path, "trash.remote_suffix")
    if "/" in trash["remote_suffix"]:
        _fail(path, "trash.remote_suffix must be a folder name, not a path")
    retention = trash["retention_days"]
    if isinstance(retention, bool) or not isinstance(retention, int) or retention <= 0:
        _fail(path, f"trash.retention_days must be a positive integer, got {retention!r}")

    schedule = s["schedule"]
    _check_keys(schedule, _SCHEDULE_KEYS, path, "schedule")
    interval = schedule["sync_interval_minutes"]
    if isinstance(interval, bool) or not isinstance(interval, int) or interval <= 0:
        _fail(path, f"schedule.sync_interval_minutes must be a positive integer, got {interval!r}")
    for key in ("purge_time", "doctor_time"):
        if not isinstance(schedule[key], str) or not _CLOCK_RE.fullmatch(schedule[key]):
            _fail(path, f"schedule.{key} must be a 24-hour 'HH:MM' time, got {schedule[key]!r}")

    notify = s["notify"]
    _check_keys(notify, _NOTIFY_KEYS, path, "notify")
    _require_bool(notify["macos_notifications"], path, "notify.macos_notifications")


def expand(path: str) -> str:
    return os.path.expanduser(path)


def mountable_remotes(settings: dict):
    return [r["name"] for r in settings["remotes"] if r.get("mount", True)]
