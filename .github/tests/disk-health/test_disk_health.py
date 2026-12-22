"""Run by test.sh inside the built image."""
import importlib.util
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("disk_health", "/usr/local/bin/disk-health.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def report(passed=True, model="Test Disk", attributes=(), statistics=None):
    table = [{"id": i, "name": n, "value": v, "raw": {"value": r}} for i, n, v, r in attributes]
    return {"model_name": model, "rotation_rate": 0, "smart_status": {"passed": passed},
            "temperature": {"current": 27}, "ata_smart_attributes": {"table": table},
            "ata_device_statistics": {"pages": [{"table": [{"name": n, "value": v} for n, v in (statistics or {}).items()]}]}}


class DiskSamples(unittest.TestCase):
    labels = 'disk="sda",model="Test Disk",type="ssd"'

    def test_healthy_disk(self):
        lines = app.disk_samples("sda", report())
        self.assertIn(f"smart_health_passed{{{self.labels}}} 1", lines)
        self.assertIn(f"smart_temperature_celsius{{{self.labels}}} 27", lines)

    def test_failed_health_check(self):
        self.assertIn(f"smart_health_passed{{{self.labels}}} 0", app.disk_samples("sda", report(passed=False)))

    def test_bad_sectors_use_the_raw_count(self):
        lines = app.disk_samples("sda", report(attributes=[(5, "Reallocated_Sector_Ct", 100, 8)]))
        self.assertIn(f'smart_bad_sectors{{{self.labels},kind="reallocated"}} 8', lines)

    def test_standard_statistics_are_used(self):
        lines = app.disk_samples("sda", report(statistics={app.LIFE_USED: 19, app.UNCORRECTABLE: 2}))
        self.assertIn(f"smart_wear_remaining_percent{{{self.labels}}} 81", lines)
        self.assertIn(f'smart_bad_sectors{{{self.labels},kind="uncorrectable"}} 2', lines)

    def test_uncorrectable_errors_are_not_listed_twice(self):
        lines = app.disk_samples("sda", report(attributes=[(187, "Reported_Uncorrect", 100, 2)],
                                               statistics={app.UNCORRECTABLE: 2}))
        self.assertEqual(sum("uncorrectable" in line for line in lines), 1)

    def test_unreadable_disk_is_reported(self):
        self.assertEqual(app.disk_samples("sda", {}), ['smart_read_ok{disk="sda"} 0'])

    def test_sleeping_disk_is_not_a_failure(self):
        self.assertEqual(app.disk_samples("sda", {"asleep": True}), ['smart_read_ok{disk="sda"} 1'])

    def test_disk_without_smart_is_left_out(self):
        self.assertEqual(app.disk_samples("sdb", {"smart_support": {"available": False}}), [])


class WearRemaining(unittest.TestCase):
    def test_standard_statistic_is_turned_into_life_left(self):
        self.assertEqual(app.wear_remaining({app.LIFE_USED: 32}), 68)

    def test_never_goes_below_zero(self):
        self.assertEqual(app.wear_remaining({app.LIFE_USED: 130}), 0)

    def test_disk_without_the_statistic_has_no_wear(self):
        self.assertIsNone(app.wear_remaining({}))


class FindDisks(unittest.TestCase):
    def test_disks_are_named_and_other_devices_left_out(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for channel, kind, block in (("sg0", "0", "sda"), ("sg1", "5", "sr0")):
                (root / channel / "device/block" / block).mkdir(parents=True)
                (root / channel / "device/type").write_text(kind + "\n", encoding="ascii")
            self.assertEqual(app.find_disks(root), {"sg0": "sda"})


class ReadDisk(unittest.TestCase):
    def read(self, **result):
        with mock.patch.object(app.subprocess, "run", return_value=mock.Mock(**result)):
            return app.read_disk("sg0")

    def test_failing_disk_is_still_read(self):
        self.assertEqual(self.read(returncode=8, stdout='{"smart_status": {"passed": false}}'),
                         {"smart_status": {"passed": False}})

    def test_standby_message_means_asleep(self):
        text = '{"smartctl": {"messages": [{"string": "Device is in STANDBY mode, exit(2)"}]}}'
        self.assertEqual(self.read(returncode=2, stdout=text), {"asleep": True})

    def test_garbage_is_unreadable(self):
        self.assertEqual(self.read(returncode=1, stdout="oops"), {})


class Server(unittest.TestCase):
    def test_serves_only_the_metrics_page(self):
        server = app.MetricsServer(("127.0.0.1", 0), "page 1\n")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        server.page = "page 2\n"
        with urllib.request.urlopen(url + "/metrics", timeout=5) as response:
            self.assertEqual(response.read(), b"page 2\n")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(url + "/etc/passwd", timeout=5)
        caught.exception.close()
        self.assertEqual(caught.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
