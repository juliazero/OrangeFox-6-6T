#!/usr/bin/env bash
# Read-only resource diagnostics.
set -u
root="$1"
while true; do
  echo "=== Runner diagnostics $(date -u +%FT%TZ) ==="
  uptime
  free -h
  df -h "$root"
  ps -eo pid,ppid,stat,etime,time,%cpu,%mem,rss,comm --sort=-%cpu | head -18
  for resource in cpu memory io; do
    if [[ -r "/proc/pressure/$resource" ]]; then
      echo "$resource pressure:"
      cat "/proc/pressure/$resource"
    fi
  done
  vmstat 1 2
  sleep 60
done
