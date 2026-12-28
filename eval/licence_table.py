"""Print a licence table for the packages pinned in a lock file, from the installed environment's metadata.

Usage (run inside an environment built from that lock file):

    python eval/licence_table.py requirements.lock.txt > /tmp/table.md

The script reads each pin, finds the installed distribution, and reports its version, its licence as stated in the
package metadata, and whether the installed package ships a licence file. It exits with status 1 if any pin is missing
or installed at another version. It does not decide licence compatibility: see THIRD_PARTY_NOTICES.md for that.
"""

from __future__ import annotations

import importlib.metadata as md
import re
import sys
from pathlib import Path

LICENCE_FILE = re.compile(r"(^|/)(LICEN[CS]E|COPYING|NOTICE)[^/]*$", re.IGNORECASE)


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_pins(path: Path) -> dict[str, tuple[str, str]]:
    pins: dict[str, tuple[str, str]] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if " @ " in line:
            name = line.split(" @ ", 1)[0].strip()
            pins[normalise(name)] = (name, "URL")
        elif "==" in line:
            name, version = line.split("==", 1)
            pins[normalise(name)] = (name.strip(), version.strip())
    return pins


def installed() -> dict[str, md.Distribution]:
    return {normalise(d.metadata.get("Name") or ""): d for d in md.distributions()}


def describe(dist: md.Distribution) -> tuple[str, str]:
    meta = dist.metadata
    licence = (meta.get("License-Expression") or meta.get("License") or "").strip()
    classifiers = [c.split("::")[-1].strip() for c in (meta.get_all("Classifier") or []) if c.startswith("License ::")]
    if not licence or licence.upper() == "UNKNOWN":
        licence = "; ".join(classifiers) + " (classifier)" if classifiers else "not stated"
    files = [str(f) for f in (dist.files or [])]
    has_file = any(LICENCE_FILE.search(f) and "dist-info" in f for f in files)
    return licence.replace("\n", " ")[:80], "yes" if has_file else "no"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    pins = read_pins(Path(argv[1]))
    dists = installed()
    problems: list[str] = []
    print("| Package | Version | Licence (installed metadata) | Licence file in package |")
    print("|---|---|---|---|")
    for key in sorted(pins):
        name, wanted = pins[key]
        dist = dists.get(key)
        if dist is None:
            problems.append(f"{name} is not installed")
            continue
        version = dist.version
        if wanted != "URL" and version != wanted:
            problems.append(f"{name} installed at {version}, lock says {wanted}")
            continue
        licence, has_file = describe(dist)
        print(f"| {dist.metadata.get('Name')} | {version} | {licence} | {has_file} |")
    for message in problems:
        print(f"PROBLEM: {message}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
