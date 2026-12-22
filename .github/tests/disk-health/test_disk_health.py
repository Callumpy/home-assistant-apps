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


def report(passed=True, model="Test Disk", attributes=()):
    table = [{"id": i, "name": n, "value": v, "raw": {"value": r}} for i, n, v, r in attributes]
    return {"model_name": model, "rotation_rate": 0, "smart_status": {"passed": passed},
            "temperature": {"current": 27}, "ata_smart_attributes": {"table": table}}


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

    def test_unreadable_disk_is_reported(self):
        self.assertEqual(app.disk_samples("sda", {}), ['smart_read_ok{disk="sda"} 0'])

    def test_sleeping_disk_is_not_a_failure(self):
        self.assertEqual(app.disk_samples("sda", {"asleep": True}), ['smart_read_ok{disk="sda"} 1'])

    def test_disk_without_smart_is_left_out(self):
        self.assertEqual(app.disk_samples("sdb", {"smart_support": {"available": False}}), [])


class WearRemaining(unittest.TestCase):
    leveling = {"id": 177, "name": "Wear_Leveling_Count", "value": 60, "raw": {"value": 1453}}
    unnamed = {"id": 169, "name": "Unknown_Attribute", "value": 100, "raw": {"value": 68}}
    named = {**unnamed, "name": "Remaining_Lifetime_Perc"}

    def test_samsung_uses_the_normalised_value(self):
        self.assertEqual(app.wear_remaining("SAMSUNG SSD 830 Series", [self.leveling]), 60)

    def test_other_makers_wear_leveling_count_is_not_trusted(self):
        self.assertIsNone(app.wear_remaining("Other SSD", [self.leveling]))

    def test_named_life_left_uses_the_raw_value(self):
        self.assertEqual(app.wear_remaining("Other SSD", [self.named]), 68)

    def test_unnamed_attribute_only_counts_for_a_known_model(self):
        self.assertEqual(app.wear_remaining("NGFF 2242 512GB SSD", [self.unnamed, self.leveling]), 68)
        self.assertIsNone(app.wear_remaining("Other SSD", [self.unnamed]))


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
