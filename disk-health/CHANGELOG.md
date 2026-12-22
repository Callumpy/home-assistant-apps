# Changelog

## Unreleased

- SSD wear comes from the standard endurance statistic, so it works on any make
  that has it. Older SSDs without it (some Samsungs) no longer show wear.
- Uncorrectable errors are also read from the standard statistics, for disks
  that only list them there.

## 1.0.1

First release: health check, bad sectors, temperature, age and wear of SATA
disks, as Prometheus metrics.
