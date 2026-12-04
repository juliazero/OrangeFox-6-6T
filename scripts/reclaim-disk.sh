#!/usr/bin/env bash
# Delete only known unused software on disposable GitHub-hosted runners.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]] || {
  echo "Disk cleanup is restricted to GitHub-hosted runners." >&2
  exit 1
}
# Previous successful sync consumed ~34 GiB; leave room for build and ccache.
target_kib=$((100 * 1024 * 1024))
free_kib() { df -Pk "$HOME" | awk 'NR==2 {print $4}'; }
enough() { [[ $(free_kib) -ge "$target_kib" ]]; }
report() { df -h "$HOME"; }
echo "Disk cleanup target: 100 GiB free"
report
for directory in /usr/local/lib/android /usr/share/dotnet /opt/hostedtoolcache/CodeQL /opt/ghc /usr/local/.ghcup /usr/local/share/boost; do
  if enough; then break; fi
  if [[ ! -d "$directory" ]]; then continue; fi
  echo "Removing $directory ..."
  start=$SECONDS
  sudo rm -rf -- "$directory"
  echo "Finished in $((SECONDS-start)) seconds"
  report
done
if ! enough && command -v docker >/dev/null; then
  echo "Disk target not reached; pruning unused Docker data ..."
  start=$SECONDS
  sudo docker system prune -af || true
  echo "Docker cleanup finished in $((SECONDS-start)) seconds"
  report
fi
if ! enough; then
  echo "::warning::Less than 100 GiB free after cleanup; build may run out of space."
fi
echo "Disk cleanup complete."
