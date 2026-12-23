#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
host=bill-fox@192.168.0.183
opts=(-o ConnectTimeout=10 -o ServerAliveInterval=30)
mode=${1:-test}
case "$mode" in test|--agent|--activate) ;; *) echo 'Use test, --agent or --activate'; exit 2;; esac
dest="opt/Alaya4-preview-$(date +%Y%m%d-%H%M%S)-$$"
echo "$host:~/$dest"
files=(alaya env.sh *.py *.cpp *.hpp *.h cuda.cu cuda_tree.cuh examples/*.alaya examples/*.obj
       modeler/*.js modeler/sculta.py sculta-main.zip SCULTA-LICENSE build/tower.obj)
COPYFILE_DISABLE=1 tar -czf - "${files[@]}" | ssh "${opts[@]}" "$host" "set -e; umask 077; mkdir -p opt; mkdir '$dest'; cd '$dest'; tar -xzf -"
ssh "${opts[@]}" "$host" "cd '$dest' && bash -s -- '$mode'" <<'REMOTE'
set -euo pipefail
umask 077
source env.sh
export BACKEND=cpu CUDA_VISIBLE_DEVICES='' ALAYA_CPU_ONLY=1
python3 test_mcp.py
python3 test_agent.py
python3 test_loop.py
if [[ $1 == --agent ]]; then
  bash alaya agent 'Radioを読み、enamelの色をアイボリーに編集し、描画してZIPを保存して'
elif [[ $1 == --activate ]]; then
  systemctl --user is-active alaya-mcp.service alaya-mcp-http.service
  dir="$HOME/.config/systemd/user/alaya-mcp.service.d"
  mkdir -p "$dir"
  file="$dir/60-alaya-preview.conf"
  if [[ -e "$file" ]]; then echo 'Preview configuration already exists'; exit 1; fi
  cat > start-worker.sh <<'WORKER'
set -eu
cd "$(dirname "$0")"
source env.sh
export BACKEND=cpu CUDA_VISIBLE_DEVICES='' ALAYA_CPU_ONLY=1
exec python3 resident.py serve
WORKER
  rollback() {
    rm -f "$file"
    systemctl --user daemon-reload
    systemctl --user restart alaya-mcp.service
  }
  trap rollback ERR
  printf '[Service]\nExecStart=\nExecStart=/bin/bash %s/start-worker.sh\n' "$PWD" > "$file"
  systemctl --user daemon-reload
  systemctl --user restart alaya-mcp.service
  sleep 2
  python3 streamable_http.py test
  trap - ERR
  echo 'Preview active. Reconnect MCP on the Mac.'
fi
REMOTE
