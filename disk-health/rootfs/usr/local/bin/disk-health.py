#!/usr/bin/env python3
"""Serve the SMART health of this machine's SATA disks as Prometheus metrics.

Every 30 minutes each disk is asked for its health with `smartctl`, through
its control channel (/dev/sgN). The only commands sent are the read-only ones
in SMARTCTL below. The results are kept in memory and served on /metrics.
"""
import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 9634
READ_INTERVAL_S = 30 * 60
SMARTCTL_TIMEOUT_S = 60
REQUEST_TIMEOUT_S = 10
SCSI_GENERIC = Path("/sys/class/scsi_generic")
SCSI_TYPE_DISK = "0"
# -n standby: don't wake a sleeping disk. The rest: identity, health, attributes, statistics.
SMARTCTL = ("smartctl", "--json", "-n", "standby", "-i", "-H", "-A", "-l", "devstat")

BAD_SECTOR_KINDS = {5: "reallocated", 187: "uncorrectable", 197: "pending", 198: "offline_uncorrectable"}
UNCORRECTABLE_ID = 187
CRC_ERRORS_ID = 199
# Standard statistics, the same on every make of disk that keeps them.
LIFE_USED = "Percentage Used Endurance Indicator"
UNCORRECTABLE = "Number of Reported Uncorrectable Errors"


def escape(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def sample(name, labels, value):
    text = ",".join(f'{key}="{escape(val)}"' for key, val in labels.items())
    return f"{name}{{{text}}} {value}"


def device_statistics(report):
    pages = report.get("ata_device_statistics", {}).get("pages", [])
    return {s["name"]: s["value"] for page in pages for s in page.get("table", []) if "value" in s}


def wear_remaining(statistics):
    """Percent of an SSD's life left, or None if the disk doesn't say."""
    if LIFE_USED not in statistics:
        return None
    return max(0, 100 - statistics[LIFE_USED])  # it can go past 100% used


def disk_samples(disk, report):
    """Metrics for one disk, from smartctl's JSON. An empty report means it couldn't be read."""
    if report.get("asleep"):
        return [sample("smart_read_ok", {"disk": disk}, 1)]
    if report.get("smart_support", {}).get("available") is False:
        return []  # a USB stick or virtual disk: it has no health data to give
    passed = report.get("smart_status", {}).get("passed")
    if passed is None:
        return [sample("smart_read_ok", {"disk": disk}, 0)]

    model = report.get("model_name", "unknown")
    labels = {"disk": disk, "model": model, "type": "ssd" if report.get("rotation_rate") == 0 else "hdd"}
    attributes = report.get("ata_smart_attributes", {}).get("table", [])
    statistics = device_statistics(report)
    optional = {
        "smart_temperature_celsius": report.get("temperature", {}).get("current"),
        "smart_power_on_hours": report.get("power_on_time", {}).get("hours"),
        "smart_wear_remaining_percent": wear_remaining(statistics),
    }
    samples = [
        sample("smart_read_ok", {"disk": disk}, 1),
        sample("smart_health_passed", labels, int(passed)),
        *(sample(name, labels, value) for name, value in optional.items() if value is not None),
    ]
    for attribute in attributes:
        number, raw = attribute["id"], attribute["raw"]["value"]
        if number in BAD_SECTOR_KINDS:
            samples.append(sample("smart_bad_sectors", {**labels, "kind": BAD_SECTOR_KINDS[number]}, raw))
        elif number == CRC_ERRORS_ID:
            samples.append(sample("smart_crc_errors", labels, raw))
    if UNCORRECTABLE in statistics and all(a["id"] != UNCORRECTABLE_ID for a in attributes):
        samples.append(sample("smart_bad_sectors", {**labels, "kind": "uncorrectable"}, statistics[UNCORRECTABLE]))
    return samples


def find_disks(root=SCSI_GENERIC):
    """Control channel to disk name, such as {"sg0": "sda"}. Leaves out CD drives and the like."""
    disks = {}
    for channel in sorted(root.glob("sg*")):
        if (channel / "device/type").read_text(encoding="ascii").strip() != SCSI_TYPE_DISK:
            continue
        names = [block.name for block in (channel / "device/block").glob("*")]
        disks[channel.name] = names[0] if names else channel.name
    return disks


def read_disk(channel):
    """smartctl's exit status is a bit mask that is non-zero for a failing disk too, so read its JSON regardless."""
    try:
        result = subprocess.run([*SMARTCTL, f"/dev/{channel}"], capture_output=True, text=True,
                                timeout=SMARTCTL_TIMEOUT_S, check=False)
        report = json.loads(result.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as error:
        print(f"{channel}: {error}")
        return {}
    messages = [m.get("string", "") for m in report.get("smartctl", {}).get("messages", [])]
    if any("STANDBY" in message for message in messages):
        return {"asleep": True}
    for message in messages:
        print(f"{channel}: {message}")
    return report


def render(samples):
    """Prometheus text format: one TYPE line per metric, its samples together."""
    lines = []
    for name in sorted({line.split("{", 1)[0] for line in samples}):
        lines += [f"# TYPE {name} gauge", *(s for s in samples if s.startswith(name + "{"))]
    return "\n".join(lines) + "\n"


def read_all():
    disks = find_disks()
    samples = [s for channel, disk in disks.items() for s in disk_samples(disk, read_disk(channel))]
    print(f"Read {len(disks)} disk(s): {', '.join(disks.values()) or 'none found'}")
    return render([*samples, sample("smart_last_read_timestamp_seconds", {}, int(time.time()))])


class MetricsServer(ThreadingHTTPServer):
    """Serves the latest page. The main loop replaces `page` after each read."""

    daemon_threads = True

    def __init__(self, address, page):
        super().__init__(address, MetricsHandler)
        self.page = page


class MetricsHandler(BaseHTTPRequestHandler):
    timeout = REQUEST_TIMEOUT_S

    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return
        body = self.server.page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        """Don't log every request."""


def main():
    """Reading stays in the main thread, so if it ever crashes the app stops instead of serving old data."""
    server = MetricsServer(("", PORT), read_all())
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Serving /metrics on port {PORT}")
    while True:
        time.sleep(READ_INTERVAL_S)
        server.page = read_all()


if __name__ == "__main__":
    main()
