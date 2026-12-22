#!/usr/bin/env bash
# Run the Disk Health app's unit tests inside its image, then start it and
# check that it serves metrics and stops cleanly.
#
#   test.sh <image>
set -euo pipefail

image=${1:?usage: test.sh <image>}
here=$(cd "$(dirname "$0")" && pwd)
readonly name=disk-health-test wait_seconds=90

cleanup() {
    local status=$?
    (( status == 0 )) || docker logs "$name" 2>&1 | tail -n 50 || true
    docker rm -f "$name" >/dev/null 2>&1 || true
    exit "$status"
}
trap cleanup EXIT

docker run --rm --network none --cap-drop ALL \
    -v "$here/test_disk_health.py:/test_disk_health.py:ro" \
    "$image" python3 /test_disk_health.py -v

docker run --rm --network none --cap-drop ALL "$image" smartctl --version | head -n 1

# --init, as Home Assistant runs it.
docker run -d --init --name "$name" --network none --cap-drop ALL "$image" >/dev/null
for (( waited = 0; ; waited++ )); do
    page=$(docker exec "$name" wget -q -O - http://127.0.0.1:9634/metrics 2>/dev/null) && break
    (( waited < wait_seconds )) || { echo "test: no metrics after ${wait_seconds}s"; exit 1; }
    sleep 1
done
grep -q '^smart_last_read_timestamp_seconds' <<<"$page" || { echo "test: no timestamp"; exit 1; }

docker stop --time 5 "$name" >/dev/null
[[ "$(docker inspect -f '{{.State.ExitCode}}' "$name")" != 137 ]] || { echo "test: had to be killed"; exit 1; }
echo "test: passed"
