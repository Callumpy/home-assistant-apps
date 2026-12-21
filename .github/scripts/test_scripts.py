"""Tests for apps.py and upstream_sync.py. Run: python3 -m unittest -v"""

from __future__ import annotations

import re
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

import apps
import upstream_sync as us

PATTERNS = [
    re.compile(r"^(?P<key>ARG VERSION)="),
    re.compile(r"^\s+(?P<key>[a-z0-9][a-z0-9_-]+)=[a-z0-9._-]+ \\$"),
]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout


def commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")


class VersionTests(unittest.TestCase):
    def test_first_release_of_a_software_version_is_point_one(self):
        self.assertEqual(apps.next_version("1.0.1.4", "1.0.2"), "1.0.2.1")

    def test_further_releases_count_up(self):
        self.assertEqual(apps.next_version("1.0.2.1", "1.0.2"), "1.0.2.2")

    def test_placeholder_zero_becomes_one(self):
        self.assertEqual(apps.next_version("1.0.2.0", "1.0.2"), "1.0.2.1")

    def test_app_without_software_version_bumps_last_number(self):
        self.assertEqual(apps.next_version("0.3.9", None), "0.3.10")

    def test_set_version_replaces_only_the_version_line(self):
        text = "name: X\nversion: 1.0.0.1\nslug: x\n"
        self.assertEqual(apps.set_version(text, "1.0.0.2"), "name: X\nversion: 1.0.0.2\nslug: x\n")


class ChangedAppsTests(unittest.TestCase):
    def test_docs_and_maintenance_changes_need_no_release(self):
        paths = ["adguard/DOCS.md", "adguard/maintenance.yaml", "adguard/translations/en.yaml",
                 "adguard/icon.png", "README.md", ".github/workflows/ci.yaml"]
        self.assertEqual(apps.apps_for_paths(paths, ["adguard"]), [])

    def test_code_changes_need_a_release(self):
        paths = ["adguard/Dockerfile", "other/rootfs/etc/x", "notanapp/file"]
        self.assertEqual(apps.apps_for_paths(paths, ["adguard", "other"]), ["adguard", "other"])


class ChangelogTests(unittest.TestCase):
    def test_unreleased_section_is_named_after_the_version(self):
        text = "# Changelog\n\n## Unreleased\n\n- Thing\n"
        self.assertEqual(apps.write_changelog(text, "1.0.2.1", "unused"),
                         "# Changelog\n\n## 1.0.2.1\n\n- Thing\n")

    def test_new_entry_goes_above_older_ones(self):
        text = "# Changelog\n\n## 1.0.2.1\n\n- Old\n"
        entry = apps.changelog_entry("1.0.2.2", "1.0.2", "https://x/v{version}", ["Fix"])
        self.assertEqual(
            apps.write_changelog(text, "1.0.2.2", entry),
            "# Changelog\n\n## 1.0.2.2\n\n- Packages [v1.0.2](https://x/v1.0.2)\n- Fix\n"
            "\n## 1.0.2.1\n\n- Old\n",
        )

    def test_entry_without_commits_says_rebuilt(self):
        self.assertIn("Rebuilt", apps.changelog_entry("1.0.0.2", None, None, []))


class NormaliseTests(unittest.TestCase):
    def test_managed_lines_take_our_values(self):
        ours = "ARG VERSION=v2\n    nginx=1.2-r0 \\\n"
        theirs = "ARG VERSION=v1\n    nginx=1.1-r0 \\\nRUN x\n"
        self.assertEqual(us.normalise(theirs, ours, PATTERNS),
                         "ARG VERSION=v2\n    nginx=1.2-r0 \\\nRUN x\n")

    def test_lines_we_dont_have_are_left_alone(self):
        self.assertEqual(us.normalise("    curl=8-r0 \\\n", "", PATTERNS), "    curl=8-r0 \\\n")


class SyncTests(unittest.TestCase):
    """End to end, with throwaway git repositories."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.up, self.repo = base / "up", base / "repo"
        for repo in (self.up, self.repo):
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")

        write(self.up / "app/Dockerfile", """
            ARG VERSION=v1
            RUN \\
                apk add \\
                    nginx=1.1-r0 \\
                && true
            COPY rootfs /
        """)
        write(self.up / "app/run.sh", "line one\nline two\nline three\n")
        write(self.up / "app/gone.txt", "bye\n")
        write(self.up / "app/.README.j2", "template\n")
        self.old = commit_all(self.up, "start")

        # Our copy: Renovate moved the pins on, and we edited run.sh's last line.
        write(self.repo / "app/Dockerfile", (self.up / "app/Dockerfile").read_text()
              .replace("VERSION=v1", "VERSION=v3").replace("nginx=1.1-r0", "nginx=1.3-r0"))
        write(self.repo / "app/run.sh", "line one\nline two\nline three, ours\n")
        write(self.repo / "app/gone.txt", "bye\n")
        write(self.repo / "app/maintenance.yaml", f"""
            upstream:
              repository: unused
              path: app
              # comment kept
              commit: {self.old}
              ignore:
                - .README.j2
              ours:
                - '^(?P<key>ARG VERSION)='
                - '^\\s+(?P<key>[a-z0-9][a-z0-9_-]+)=[a-z0-9._-]+ \\\\$'
        """)
        commit_all(self.repo, "ours")

    def tearDown(self):
        self.tmp.cleanup()

    def test_upstream_changes_merge_around_ours(self):
        # Upstream: bumps its pins (should be ignored), adds a Dockerfile line,
        # edits run.sh's first line, deletes gone.txt, adds new.sh, edits the
        # ignored template.
        df = (self.up / "app/Dockerfile").read_text()
        write(self.up / "app/Dockerfile", df.replace("VERSION=v1", "VERSION=v2")
              .replace("nginx=1.1-r0", "nginx=1.2-r0") + "HEALTHCHECK x\n")
        write(self.up / "app/run.sh", "line ONE\nline two\nline three\n")
        (self.up / "app/gone.txt").unlink()
        write(self.up / "app/new.sh", "#!/bin/sh\n")
        git(self.up, "add", "-A")
        git(self.up, "update-index", "--chmod=+x", "app/new.sh")
        write(self.up / "app/.README.j2", "changed\n")
        new = commit_all(self.up, "upstream changes")

        result, log = us.sync(self.repo, "app", self.up)

        self.assertEqual(result.conflicts, [])
        self.assertIn("upstream changes", log)
        dockerfile = (self.repo / "app/Dockerfile").read_text()
        self.assertIn("ARG VERSION=v3", dockerfile)
        self.assertIn("nginx=1.3-r0", dockerfile)
        self.assertIn("HEALTHCHECK x", dockerfile)
        self.assertEqual((self.repo / "app/run.sh").read_text(),
                         "line ONE\nline two\nline three, ours\n")
        self.assertFalse((self.repo / "app/gone.txt").exists())
        self.assertIn("100755", git(self.repo, "ls-files", "-s", "app/new.sh"))
        self.assertFalse((self.repo / "app/.README.j2").exists())
        maintenance = (self.repo / "app/maintenance.yaml").read_text()
        self.assertIn(f"commit: {new}", maintenance)
        self.assertIn("# comment kept", maintenance)

    def test_only_managed_lines_changing_leaves_files_alone(self):
        df = (self.up / "app/Dockerfile").read_text()
        write(self.up / "app/Dockerfile", df.replace("VERSION=v1", "VERSION=v2"))
        commit_all(self.up, "bump")

        result, _ = us.sync(self.repo, "app", self.up)

        self.assertEqual((result.changed, result.conflicts), ([], []))
        self.assertIn("ARG VERSION=v3", (self.repo / "app/Dockerfile").read_text())

    def test_clashing_edits_are_reported_with_markers(self):
        write(self.up / "app/run.sh", "line one\nline two\nline three, theirs\n")
        commit_all(self.up, "clash")

        result, _ = us.sync(self.repo, "app", self.up)

        self.assertEqual(result.conflicts, ["run.sh"])
        self.assertIn("<<<<<<< this repository", (self.repo / "app/run.sh").read_text())

    def test_nothing_new_upstream_is_a_no_op(self):
        result, log = us.sync(self.repo, "app", self.up)
        self.assertEqual((result.changed, result.conflicts, log), ([], [], ""))


if __name__ == "__main__":
    unittest.main()
