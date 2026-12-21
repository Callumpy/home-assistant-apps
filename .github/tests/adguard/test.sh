#!/usr/bin/env bash
# Start the AdGuard Home app against a fake Supervisor and check that it
# serves DNS (IPv4 and local IPv6), runs the expected AdGuard Home version,
# leaves out the global IPv6 address, and survives a restart.
#
#   test.sh <image>
set -euo pipefail

image=${1:?usage: test.sh <image>}
here=$(cd "$(dirname "$0")" && pwd)
app_dir="$here/../../../adguard"
work=$(mktemp -d)

readonly net=apptest net_hassio=apptest-hassio
readonly app_ip=172.31.250.10 app_ip6=fd00:5afe::10 hassio_ip=172.31.251.10
readonly supervisor_ip=172.31.250.2
readonly global_ip6=2001:db8::10   # in supervisor.json, but not on the container
readonly wait_seconds=120

log() { echo "test: $*"; }

cleanup() {
    local status=$?
    if (( status != 0 )); then
        log "FAILED; app log:"
        docker logs app 2>&1 | tail -n 100 || true
        log "supervisor requests:"
        docker logs supervisor 2>&1 | tail -n 50 || true
    fi
    docker rm -f app supervisor >/dev/null 2>&1 || true
    docker network rm "$net" "$net_hassio" >/dev/null 2>&1 || true
    sudo rm -rf "$work" || true
    exit "$status"
}
trap cleanup EXIT

dns_answers() {
    # Any reply at all (even SERVFAIL without internet) means it's listening.
    dig +time=2 +tries=1 "@$1" example.com A | grep -q 'status:'
}

wait_for_dns() {
    local waited
    for (( waited = 0; waited < wait_seconds; waited += 2 )); do
        if [[ "$(docker inspect -f '{{.State.Running}}' app)" != "true" ]]; then
            log "the app stopped"
            return 1
        fi
        if dns_answers "$app_ip"; then
            log "DNS answers on $app_ip after ${waited}s"
            return 0
        fi
        sleep 2
    done
    log "no DNS answer on $app_ip after ${wait_seconds}s"
    return 1
}

check_running_app() {
    wait_for_dns
    dns_answers "$app_ip6" || { log "no DNS answer on $app_ip6"; return 1; }
    log "DNS answers on $app_ip6"

    local bind_hosts
    bind_hosts=$(docker exec app yq e '.dns.bind_hosts[]' /data/adguard/AdGuardHome.yaml)
    if grep -qx "$global_ip6" <<<"$bind_hosts"; then
        log "listening on the global address $global_ip6"
        return 1
    fi
    grep -qx "$app_ip6" <<<"$bind_hosts" || { log "not listening on $app_ip6"; return 1; }

    docker exec app curl -fsS -o /dev/null http://127.0.0.1:45158/ \
        || { log "web interface not answering"; return 1; }
    # Ingress only lets the Supervisor's address in, so 403 means NGINX is up.
    # NGINX starts after AdGuard Home answers, so give it a moment.
    local code waited
    for (( waited = 0; waited < 30; waited++ )); do
        code=$(curl -s -o /dev/null -w '%{http_code}' "http://$hassio_ip:8099/" || true)
        [[ "$code" == "403" ]] && break
        sleep 1
    done
    [[ "$code" == "403" ]] || { log "ingress answered $code, expected 403"; return 1; }
    log "web interface and ingress up"
}

expected=$(sed -nE 's/^ARG ADGUARD_HOME_VERSION="?([^"]+)"?$/\1/p' "$app_dir/Dockerfile")

docker network create --subnet 172.31.250.0/24 --ipv6 --subnet fd00:5afe::/64 "$net" >/dev/null
docker network create --subnet 172.31.251.0/24 "$net_hassio" >/dev/null

docker run -d --name supervisor --network "$net" --ip "$supervisor_ip" \
    --network-alias supervisor \
    -v "$here/../mock-supervisor/server.py:/server.py:ro" \
    -v "$here/supervisor.json:/routes.json:ro" \
    python:3.13-alpine python3 /server.py /routes.json >/dev/null

# The app asks the Supervisor for its settings first thing, so wait for it.
for (( waited = 0; ; waited++ )); do
    curl -fsS -o /dev/null "http://$supervisor_ip/supervisor/ping" && break
    (( waited < 30 )) || { log "fake Supervisor didn't start"; exit 1; }
    sleep 1
done

mkdir -p "$work/data"
docker create --name app --network "$net" --ip "$app_ip" --ip6 "$app_ip6" \
    -e SUPERVISOR_TOKEN=test -v "$work/data:/data" "$image" >/dev/null
docker network connect --ip "$hassio_ip" "$net_hassio" app
docker start app >/dev/null

check_running_app

version=$(docker exec app /opt/AdGuardHome/AdGuardHome --version)
log "$version"
grep -qF "version $expected" <<<"$version" || { log "expected $expected"; exit 1; }

log "restarting"
docker restart app >/dev/null
check_running_app

log "passed"
