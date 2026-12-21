#!/usr/bin/env python3
"""Release helpers for the apps in this repository.

  apps.py list                         every app folder, as JSON
  apps.py changed <before> <after>     apps that need a new release, as JSON
  apps.py next-version <app>           the version the app's next release gets
  apps.py release <app> <version>      set the version and write the changelog

An app is a top-level folder with a config.yaml. Its maintenance.yaml (read
here with a regex, so no YAML library is needed) can name `version_arg`, the
Dockerfile ARG holding the packaged software's version, and `release_notes`, a
URL with `{version}` in it.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ZERO_SHA = "0" * 40

# Changes to these don't need a new image: Home Assistant reads them straight
# from the repository.
NO_RELEASE_PATTERNS = (
    re.compile(r"^[^/]+/maintenance\.yaml$"),
    re.compile(r"^[^/]+/[^/]+\.md$"),
    re.compile(r"^[^/]+/translations/"),
    re.compile(r"^[^/]+/(icon|logo)\.png$"),
)

VERSION_LINE = re.compile(r"^version:\s*['\"]?([^'\"\s]+)['\"]?\s*$", re.MULTILINE)
UNRELEASED = "## Unreleased"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def list_apps(root: Path = ROOT) -> list[str]:
    return sorted(
        p.parent.name
        for p in root.glob("*/config.yaml")
        if not p.parent.name.startswith(".")
    )


def needs_release(path: str) -> bool:
    return not any(p.search(path) for p in NO_RELEASE_PATTERNS)


def apps_for_paths(paths: list[str], apps: list[str]) -> list[str]:
    changed = {p.split("/", 1)[0] for p in paths if "/" in p and needs_release(p)}
    return sorted(changed & set(apps))


def changed_apps(before: str, after: str) -> list[str]:
    apps = list_apps()
    if not before or before == ZERO_SHA:
        return apps
    try:
        paths = git("diff", "--name-only", before, after).splitlines()
    except subprocess.CalledProcessError:
        # `before` isn't in the history (a force push): release everything.
        return apps
    return apps_for_paths(paths, apps)


def maintenance_value(app_dir: Path, key: str) -> str | None:
    path = app_dir / "maintenance.yaml"
    if not path.exists():
        return None
    match = re.search(
        rf"^{re.escape(key)}:\s*['\"]?([^'\"\n#]+?)['\"]?\s*(#.*)?$",
        path.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    return match.group(1) if match else None


def software_version(app_dir: Path) -> str | None:
    arg = maintenance_value(app_dir, "version_arg")
    if not arg:
        return None
    dockerfile = (app_dir / "Dockerfile").read_text(encoding="utf-8")
    match = re.search(
        rf"^ARG {re.escape(arg)}=['\"]?v?([^'\"\s]+)['\"]?\s*$", dockerfile, re.MULTILINE
    )
    if not match:
        raise SystemExit(f"{app_dir.name}: no ARG {arg}= line in the Dockerfile")
    return match.group(1)


def current_version(app_dir: Path) -> str:
    match = VERSION_LINE.search((app_dir / "config.yaml").read_text(encoding="utf-8"))
    if not match:
        raise SystemExit(f"{app_dir.name}: no version line in config.yaml")
    return match.group(1)


def next_version(current: str, software: str | None) -> str:
    """<software>.<n>, n counting releases of that software version.

    Without a software version, the last number of the current one goes up.
    """
    if software:
        prefix = software + "."
        rest = current[len(prefix):] if current.startswith(prefix) else ""
        return f"{software}.{int(rest) + 1}" if rest.isdigit() else f"{software}.1"
    parts = current.split(".")
    if not parts[-1].isdigit():
        raise SystemExit(f"can't work out the version after {current!r}")
    parts[-1] = str(int(parts[-1]) + 1)
    return ".".join(parts)


def set_version(config_text: str, version: str) -> str:
    new, count = VERSION_LINE.subn(f"version: {version}", config_text, count=1)
    if count != 1:
        raise SystemExit("no version line in config.yaml")
    return new


def release_subjects(app: str) -> list[str]:
    """Commit subjects touching the app since its last release."""
    last = git(
        "log", "-1", "--format=%H", f"--grep=^chore({app}): release ", "--", app
    ).strip()
    span = [f"{last}..HEAD"] if last else ["HEAD"]
    subjects = git("log", "--format=%s", "--no-merges", *span, "--", app).splitlines()
    return [s for s in subjects if not s.startswith(f"chore({app}): release ")]


def changelog_entry(
    version: str, software: str | None, notes_url: str | None, subjects: list[str]
) -> str:
    lines = [f"## {version}", ""]
    if software and notes_url:
        url = notes_url.replace("{version}", software)
        lines.append(f"- Packages [v{software}]({url})")
    lines += [f"- {s}" for s in subjects] or ["- Rebuilt with updated dependencies"]
    return "\n".join(lines) + "\n"


def write_changelog(text: str, version: str, entry: str) -> str:
    """Name the Unreleased section after the version, or add the entry."""
    if UNRELEASED in text:
        return text.replace(UNRELEASED, f"## {version}", 1)
    header, sep, rest = text.partition("\n## ")
    if not sep:
        return text.rstrip("\n") + "\n\n" + entry
    return header.rstrip("\n") + "\n\n" + entry + "\n## " + rest


def release(app: str, version: str) -> None:
    app_dir = ROOT / app
    config = app_dir / "config.yaml"
    config.write_text(set_version(config.read_text(encoding="utf-8"), version), encoding="utf-8")

    changelog = app_dir / "CHANGELOG.md"
    text = changelog.read_text(encoding="utf-8") if changelog.exists() else "# Changelog\n"
    entry = changelog_entry(
        version,
        software_version(app_dir),
        maintenance_value(app_dir, "release_notes"),
        release_subjects(app),
    )
    changelog.write_text(write_changelog(text, version, entry), encoding="utf-8")


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        raise SystemExit(__doc__)
    command, args = argv[1], argv[2:]
    if command == "list":
        print(json.dumps(list_apps()))
    elif command == "changed" and len(args) == 2:
        print(json.dumps(changed_apps(*args)))
    elif command == "next-version" and len(args) == 1:
        app_dir = ROOT / args[0]
        print(next_version(current_version(app_dir), software_version(app_dir)))
    elif command == "release" and len(args) == 2:
        release(*args)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
