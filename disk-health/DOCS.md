# Disk Health

Reads the SMART health of the machine's SATA disks and serves it as metrics for
Prometheus. It finds the disks itself, so there's nothing to configure.

## Setting it up

1. Install and start the app.
1. Point Prometheus at port 9634 on your Home Assistant machine:

   ```yaml
   scrape_configs:
     - job_name: disk-health
       static_configs:
         - targets: ["homeassistant.local:9634"]
   ```

Disks are read when the app starts and every 30 minutes after. A sleeping disk
isn't woken.

## Metrics

| Metric | Meaning |
|---|---|
| `smart_read_ok` | 1 if the disk answered (or is asleep), 0 if it couldn't be read |
| `smart_health_passed` | The disk's own verdict: 1 passed, 0 failing |
| `smart_bad_sectors` | Count, by `kind`: `reallocated`, `uncorrectable`, `pending`, `offline_uncorrectable` |
| `smart_crc_errors` | Transfer errors, usually a bad cable |
| `smart_temperature_celsius` | Temperature |
| `smart_power_on_hours` | Hours powered on |
| `smart_wear_remaining_percent` | SSD life left, from the standard "Percentage Used Endurance Indicator". Some older SSDs don't have it |
| `smart_last_read_timestamp_seconds` | When the disks were last read |

A disk only has the metrics it reports. Labels are `disk` (such as `sda`),
`model` and `type` (`ssd` or `hdd`). Serial numbers aren't included.

Alerts worth having:

- `smart_health_passed == 0`
- `sum by (disk) (smart_bad_sectors) > 0`
- `smart_read_ok == 0`
- `time() - smart_last_read_timestamp_seconds > 5400`

## What it can access

- **Your disks' control channels** (`/dev/sg0` to `/dev/sg7`), with the
  `SYS_RAWIO` permission `smartctl` needs. Home Assistant doesn't give apps the
  storage device of the disk it runs on, but that block doesn't cover the
  control channel.
- **What that means:** the app only asks for health data, but Linux has no
  "health only" permission. A control channel accepts any command, including
  ones that erase the disk, so only install this if you trust the code. It's
  [one short script][script] plus `smartctl`, and updates to it are checked by
  a person before release.
- **Nothing else:** no access to Home Assistant, your files or the internet is
  used.

The metrics page has no login. Anyone on your network can see your disks'
models and health. Don't expose it to the internet.

## Not supported

- **NVMe disks:** reading them needs `SYS_ADMIN`, a much broader permission that
  every install would get.
- **Some USB adapters** don't pass health data on. Their disks show
  `smart_read_ok 0`, or don't appear.

[script]: https://github.com/Callumpy/home-assistant-apps/blob/main/disk-health/rootfs/usr/local/bin/disk-health.py
