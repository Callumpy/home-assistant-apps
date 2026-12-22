# Disk Health

Reads the SMART health of the machine's SATA disks every 30 minutes and serves
it to [Prometheus](https://prometheus.io/), so Grafana can graph it and warn
you before a disk fails. It includes the disk Home Assistant runs on, and works
with Protection mode on.

NVMe disks aren't supported. See [the docs][docs] for the metrics, what access
it has to your disks, and example alerts.

[docs]: https://github.com/Callumpy/home-assistant-apps/blob/main/disk-health/DOCS.md
