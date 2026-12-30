#!/bin/sh
# SwiftBar/xbar menu-bar prototype for Pareto EasyMount.
KIT="${EASYMOUNT_KIT:-$HOME/personal-tools/rclone-sync-kit}"
BIN="$KIT/bin/kit-mount"
if [ ! -x "$BIN" ]; then echo "EasyMount ⚠"; echo "---"; echo "kit-mount not found at $BIN"; exit 0; fi
STATUS="$($BIN status 2>&1)"
if printf "%s\n" "$STATUS" | grep -q "not mounted"; then echo "EasyMount ⚠"; else echo "EasyMount ✓"; fi
echo "---"
printf "%s\n" "$STATUS" | while IFS= read -r line; do remote=$(printf "%s\n" "$line" | awk "{print \$1}"); echo "$line | font=Menlo size=11"; echo "--Open folder | shell=open param1=$HOME/Cloud/$remote terminal=false"; echo "--Remount | shell=$BIN param1=agents param2=load param3=$remote terminal=false refresh=true"; echo "--Disconnect | shell=$BIN param1=stop param2=$remote terminal=false refresh=true"; done
echo "---"
echo "Refresh | refresh=true"
