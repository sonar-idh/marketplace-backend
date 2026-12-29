#!/usr/bin/env bash
# Start run_pipeline.py on a remote server and follow its log over SSH.
#
# Usage: ./start_remote_build.sh <server> [run_pipeline.py options...]
#   e.g. ./start_remote_build.sh user@server001 --download-gnd
#
# The run is started with nohup and keeps going if the connection drops or you press Ctrl+C (that only stops following the log). 
# The script exits with the exit code of run_pipeline.py once the run has finished.
#
# REMOTE_DIR: qlever/ directory on the server, relative to the remote home or absolute (default: marketplace-backend/qlever).
set -euo pipefail

if [[ $# -lt 1 || $1 == -h || $1 == --help ]]; then
  sed -n '2,10s/^# \{0,1\}//p' "$0"
  exit 2
fi

server=$1
shift
remote_dir=${REMOTE_DIR:-marketplace-backend/qlever}

# Arguments are quoted here and passed to the remote bash, which reads the script below from stdin.
ssh "$server" "bash -s -- $(printf '%q ' "$remote_dir" "$@")" <<'EOF'
set -eu
cd "$1"
shift
mkdir -p logs
set -a
. ~/.config/sonar/pipeline.env
set +a

log=logs/run_$(date +%F_%H%M).log
nohup sh -c 'python3 -u run_pipeline.py "$@"; echo "=== exit code: $?"' sh "$@" \
  > "$log" 2>&1 < /dev/null &
pid=$!

echo "Started run_pipeline.py (pid $pid), log: $PWD/$log"
echo "Ctrl+C stops following the log only, the run keeps going."
echo
sleep 1
tail --pid="$pid" -n +1 -f "$log"

code=$(tail -n 1 "$log" | sed -n 's/^=== exit code: //p')
exit "${code:-1}"
EOF
