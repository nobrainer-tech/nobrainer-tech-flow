#!/usr/bin/env bash
# Linux readback of the Skills extension through openai/mcpfs (a developer demo):
# start the local server, mount it with FUSE, read a skill, check its bytes against
# the pinned release, and print a tool's help. Run from mcp/ after `npm ci`.
# Usage: scripts/mcpfs-readback.sh /path/to/mcpfs-fusefs [port]
set -euo pipefail

driver=$1
port=${2:-8787}
commit=$(node -e 'process.stdout.write(JSON.parse(require("fs").readFileSync("content/SOURCE.json","utf8")).commit)')
work=$(mktemp -d)
mount=$work/mcp
mkdir "$mount"
server_pid=''
mount_pid=''

cleanup() {
    if mountpoint -q "$mount"; then fusermount3 -uz -- "$mount" || true; fi
    for pid in "$mount_pid" "$server_pid"; do
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
    rm -rf -- "$work"
}
trap cleanup EXIT

node scripts/serve.ts --port "$port" &
server_pid=$!
for _ in $(seq 1 100); do
    if curl -s -o /dev/null "http://127.0.0.1:$port/"; then break; fi
    sleep 0.1
done

"$driver" mount "http://127.0.0.1:$port/mcp" "$mount" &
mount_pid=$!
for _ in $(seq 1 100); do
    if mountpoint -q "$mount"; then break; fi
    if ! kill -0 "$mount_pid" 2>/dev/null; then
        wait "$mount_pid" || true
        echo "MCPFS_FAILED: the mount exited before it was ready" >&2
        exit 1
    fi
    sleep 0.1
done
mountpoint -q "$mount" || { echo "MCPFS_FAILED: the mount did not become ready" >&2; exit 1; }

ls "$mount" "$mount/skills"
skill=$mount/skills/nobrainer-tech-flow/SKILL.md
head -5 "$skill"
git -C .. show "$commit:skills/nobrainer-tech-flow/SKILL.md" > "$work/released.md"
cmp "$skill" "$work/released.md"
"$mount/tools/start_flow_task" --help
echo "MCPFS_OK: skill bytes equal the pinned release and the tool help printed"
