#!/bin/sh
# SwiftBar/xbar menu-bar prototype for Pareto EasyMount.
#
# Disconnect action: the plugin re-invokes itself as
# `easymount.1m.sh disconnect <kit-mount> <remote>`. The LaunchAgent
# must be unloaded before unmounting, or launchd's KeepAlive restarts
# `kit-mount serve` and the drive remounts itself within seconds.
if [ "$1" = "disconnect" ]; then
  "$2" agents unload "$3"
  exec "$2" stop "$3"
fi
KIT="${EASYMOUNT_KIT:-$HOME/personal-tools/rclone-sync-kit}"
BIN="$KIT/bin/kit-mount"
if [ ! -x "$BIN" ]; then echo "EasyMount ⚠"; echo "---"; printf "kit-mount not found at %s\n" "$BIN" | sed 's#|#¦#g'; exit 0; fi
STATUS="$("$BIN" status 2>&1)"
if [ $? -ne 0 ]; then
  echo "EasyMount ⚠"
  echo "---"
  echo "kit-mount status failed:"
  # xbar splits labels at "|", so display text must not contain one.
  printf "%s\n" "$STATUS" | sed 's#|#¦#g'
  echo "---"
  echo "Refresh | refresh=true"
  exit 0
fi
if printf "%s\n" "$STATUS" | grep -q "not mounted"; then echo "EasyMount ⚠"; else echo "EasyMount ✓"; fi
echo "---"
printf "%s\n" "$STATUS" | while IFS= read -r line; do
  # Diagnostic lines ("last error: ...") follow an unmounted drive
  # row; show them as labels, not as a drive named "last" with
  # Remount/Disconnect actions. Drive rows are space-padded too,
  # so match the trimmed text, not leading whitespace alone.
  trimmed=${line#"${line%%[! ]*}"}
  case "$trimmed" in
    "last error: "*)
      echo "$(printf "%s" "$line" | sed 's#|#¦#g') | font=Menlo size=11"
      continue ;;
  esac
  remote=$(printf "%s\n" "$line" | awk "{print \$1}")
  [ -n "$remote" ] || continue
  # Status lines end with the resolved mountpoint (honoring the
  # configured mount.base_dir); take it from the first " /" so a
  # mountpoint containing spaces survives.
  case "$line" in
    *" /"*) mp="/${line#* /}" ;;
    *) mp="" ;;
  esac
  # Label only: keep the original $mp for the Open folder argument.
  label=$(printf "%s" "$line" | sed 's#|#¦#g')
  echo "$label | font=Menlo size=11"
  if [ -n "$mp" ]; then
    echo "--Open folder | shell=open param1=\"$mp\" terminal=false"
  fi
  echo "--Remount | shell=\"$BIN\" param1=agents param2=load param3=\"$remote\" terminal=false refresh=true"
  echo "--Disconnect | shell=\"$0\" param1=disconnect param2=\"$BIN\" param3=\"$remote\" terminal=false refresh=true"
done
echo "---"
echo "Refresh | refresh=true"
