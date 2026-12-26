#!/bin/sh
# Says where a held command will be shown.
command -v gatepost >/dev/null 2>&1 || exit 0
out=$(gatepost where 2>/dev/null)
case "$out" in
  "tap "*) echo "gatepost: approvals go to ${out#tap }; wait for the tap." ;;
esac
exit 0
