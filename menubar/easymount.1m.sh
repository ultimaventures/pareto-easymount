#!/bin/sh
# SwiftBar/xbar menu-bar prototype for Pareto EasyMount.
KIT="${EASYMOUNT_KIT:-$HOME/personal-tools/rclone-sync-kit}"
BIN="$KIT/bin/kit-mount"
if [ ! -x "$BIN" ]; then echo "EasyMount ⚠"; echo "---"; echo "kit-mount not found at $BIN"; exit 0; fi
STATUS="$("$BIN" status 2>&1)"
if [ $? -ne 0 ]; then
  echo "EasyMount ⚠"
  echo "---"
  printf "%s\n" "$STATUS" | while IFS= read -r line; do echo "$line | font=Menlo size=11"; done
  echo "---"
  echo "Refresh | refresh=true"
  exit 0
fi
if printf "%s\n" "$STATUS" | grep -q "not mounted"; then echo "EasyMount ⚠"; else echo "EasyMount ✓"; fi
echo "---"
printf "%s\n" "$STATUS" | while IFS= read -r line; do remote=$(printf "%s\n" "$line" | awk '{print $1}'); mountpoint=$(printf "%s\n" "$line" | awk '{print $NF}'); echo "$line | font=Menlo size=11"; echo "--Open folder | shell=open param1=$mountpoint terminal=false"; echo "--Remount | shell=\"$BIN\" param1=agents param2=load param3=$remote terminal=false refresh=true"; echo "--Disconnect | shell=\"$BIN\" param1=stop param2=$remote terminal=false refresh=true"; done
echo "---"
echo "Refresh | refresh=true"
