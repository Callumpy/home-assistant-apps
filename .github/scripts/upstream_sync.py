#!/usr/bin/env python3
"""Merge an app's new upstream commits into this repository.

  upstream_sync.py <app>

Reads <app>/maintenance.yaml (`upstream:` repository, path, commit, ignore,
ours), and takes upstream's changes to its path since `commit`, file by file,
with a three-way merge (`git merge-file`) against this repository's copy. So
our own changes survive, and a clash is marked like any merge conflict.

Lines matching the `ours` patterns (versions and pins that this repository's
Renovate keeps current) are first set to our values in both upstream versions,
so upstream bumping them is no change at all, rather than a clash.

Changed files are staged and the recorded commit updated. Prints a summary,
and writes `changed`, `conflicts` and `log` to $GITHUB_OUTPUT when set.
Exit code 0 either way; conflicts are reported, not fatal.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMMIT_LINE = re.compile(r"^(\s*commit:\s*)['\"]?[0-9a-f]{40}['\"]?", re.MULTILINE)


@dataclass
class Result:
    changed: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def run(*args: str, cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, check=check, capture_output=True)


def git_out(repo: Path, *args: str) -> str:
    return run("git", *args, cwd=repo).stdout.decode()


def normalise(text: str, ours_text: str, patterns: list[re.Pattern]) -> str:
    """Replace lines matching a pattern with our line of the same key."""
    if not patterns:
        return text
    mine: dict[tuple[int, str], str] = {}
    for line in ours_text.splitlines(keepends=True):
        for i, pattern in enumerate(patterns):
            match = pattern.search(line)
            if match:
                mine.setdefault((i, match.group("key")), line)
                break
    out = []
    for line in text.splitlines(keepends=True):
        for i, pattern in enumerate(patterns):
            match = pattern.search(line)
            if match:
                line = mine.get((i, match.group("key")), line)
                break
        out.append(line)
    return "".join(out)


def is_text(data: bytes) -> bool:
    if b"\0" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def merge_text(ours: str, base: str, theirs: str) -> tuple[str, bool]:
    """Three-way merge. Returns the result and whether it has conflicts."""
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, text in (("ours", ours), ("base", base), ("theirs", theirs)):
            path = Path(tmp) / name
            path.write_bytes(text.encode())
            paths.append(str(path))
        proc = subprocess.run(
            ["git", "merge-file", "-p",
             "-L", "this repository", "-L", "upstream before", "-L", "upstream now",
             *paths],
            capture_output=True,
        )
    if proc.returncode < 0 or proc.returncode > 127:
        raise RuntimeError(proc.stderr.decode())
    return proc.stdout.decode(), proc.returncode > 0


class Sync:
    def __init__(self, repo: Path, app: str, upstream_dir: Path, settings: dict):
        self.repo = repo
        self.app = app
        self.up = upstream_dir
        self.path = settings["path"].strip("/")
        self.ignore = set(settings.get("ignore") or [])
        self.patterns = [re.compile(p) for p in settings.get("ours") or []]
        self.result = Result()

    def show(self, commit: str, rel: str) -> bytes:
        return run("git", "show", f"{commit}:{self.path}/{rel}", cwd=self.up).stdout

    def mode(self, commit: str, rel: str) -> str:
        out = git_out(self.up, "ls-tree", commit, "--", f"{self.path}/{rel}")
        return out.split()[0] if out else ""

    def write(self, rel: str, data: bytes, mode: str) -> None:
        target = self.repo / self.app / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755 if mode == "100755" else 0o644)
        run("git", "add", "--", f"{self.app}/{rel}", cwd=self.repo)
        if mode == "100755":
            run("git", "update-index", "--chmod=+x", "--", f"{self.app}/{rel}", cwd=self.repo)
        self.result.changed.append(rel)

    def conflict(self, rel: str) -> None:
        self.result.conflicts.append(rel)

    def apply(self, old: str, new: str) -> Result:
        diff = git_out(
            self.up, "diff", "--name-status", "--no-renames", old, new, "--", self.path
        )
        for line in diff.splitlines():
            status, upath = line.split("\t", 1)
            rel = upath[len(self.path) + 1:]
            if rel in self.ignore:
                self.result.skipped.append(rel)
                continue
            getattr(self, f"_{status[0].lower()}", self._other)(old, new, rel)
        return self.result

    def _ours(self, rel: str) -> bytes | None:
        path = self.repo / self.app / rel
        return path.read_bytes() if path.exists() else None

    def _a(self, old: str, new: str, rel: str) -> None:
        theirs, ours = self.show(new, rel), self._ours(rel)
        if ours is None:
            self.write(rel, theirs, self.mode(new, rel))
        elif ours != theirs:
            self.conflict(rel)

    def _d(self, old: str, new: str, rel: str) -> None:
        base, ours = self.show(old, rel), self._ours(rel)
        if ours is None:
            return
        if is_text(base) and is_text(ours):
            base = normalise(base.decode(), ours.decode(), self.patterns).encode()
        if ours == base:
            run("git", "rm", "-q", "--", f"{self.app}/{rel}", cwd=self.repo)
            self.result.changed.append(rel)
        else:
            self.conflict(rel)

    def _m(self, old: str, new: str, rel: str) -> None:
        base, theirs, ours = self.show(old, rel), self.show(new, rel), self._ours(rel)
        mode = self.mode(new, rel)
        if ours is None:
            self.conflict(rel)
            return
        if not (is_text(base) and is_text(theirs) and is_text(ours)):
            if ours == base:
                self.write(rel, theirs, mode)
            elif ours != theirs:
                self.conflict(rel)
            return
        ours_text = ours.decode()
        base_n = normalise(base.decode(), ours_text, self.patterns)
        theirs_n = normalise(theirs.decode(), ours_text, self.patterns)
        mode_changed = self.mode(old, rel) != mode
        if base_n == theirs_n and not mode_changed:
            return  # only lines we manage changed
        merged, clash = merge_text(ours_text, base_n, theirs_n)
        if merged != ours_text or mode_changed:
            self.write(rel, merged.encode(), mode)
        if clash:
            self.conflict(rel)

    def _other(self, old: str, new: str, rel: str) -> None:
        self.conflict(rel)


def record_commit(maintenance: Path, commit: str) -> None:
    text = maintenance.read_text(encoding="utf-8")
    new, count = COMMIT_LINE.subn(lambda m: m.group(1) + commit, text, count=1)
    if count != 1:
        raise SystemExit(f"no upstream commit line in {maintenance}")
    maintenance.write_text(new, encoding="utf-8")


def set_output(**values: str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if not target:
        return
    with open(target, "a", encoding="utf-8") as out:
        for key, value in values.items():
            delimiter = "EOF_" + os.urandom(8).hex()
            out.write(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")


def sync(repo: Path, app: str, upstream_dir: Path | None = None) -> tuple[Result, str]:
    maintenance = repo / app / "maintenance.yaml"
    settings = yaml.safe_load(maintenance.read_text(encoding="utf-8"))["upstream"]
    old = settings["commit"]

    with tempfile.TemporaryDirectory() as tmp:
        up = upstream_dir
        if up is None:
            up = Path(tmp) / "upstream"
            run("git", "clone", "--quiet", "--filter=blob:none", "--no-checkout",
                settings["repository"], str(up), cwd=repo)
        new = git_out(up, "rev-parse", "HEAD").strip()
        if new == old:
            return Result(), ""
        log = git_out(up, "log", "--format=%h %s", f"{old}..{new}", "--", settings["path"])
        result = Sync(repo, app, up, settings).apply(old, new)

    record_commit(maintenance, new)
    run("git", "add", "--", f"{app}/maintenance.yaml", cwd=repo)
    return result, log.strip()


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    app = argv[1]
    result, log = sync(ROOT, app)
    print(f"{app}: upstream commits merged:\n{log or '(none)'}")
    print(f"changed: {result.changed}\nconflicts: {result.conflicts}\nignored: {result.skipped}")
    set_output(
        changed="true" if (log or result.changed) else "false",
        conflicts="\n".join(result.conflicts),
        log=log,
    )


if __name__ == "__main__":
    main(sys.argv)
