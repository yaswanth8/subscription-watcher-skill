#!/usr/bin/env python3
"""Build dist/subscription-watcher.zip and dist/subscription-watcher.skill from subscription-watcher/.

Usage:
    python3 tools/build.py          rebuild both files
    python3 tools/build.py --check  fail if VERSION and SKILL.md disagree, or dist/ is stale (CI)

The archives hold the skill folder at their root (subscription-watcher/SKILL.md ...), which is what
Claude.ai's Customize > Skills upload expects. Entries are sorted and time-stamped 1980-01-01 so the
same source always gives byte-identical archives and --check can compare them file for file.
"""
import io
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "subscription-watcher"
SKILL = ROOT / NAME
DIST = ROOT / "dist"
SKIP = {"__pycache__", ".DS_Store"}


def version_ok():
    v = (SKILL / "VERSION").read_text().strip()
    md = (SKILL / "SKILL.md").read_text()
    m = re.search(r"^Version: (\S+)", md, re.M)
    if not m or m.group(1) != v:
        sys.exit(f"VERSION is {v} but SKILL.md says {m.group(1) if m else 'nothing'}")
    if not md.startswith("---\nname: " + NAME + "\n"):
        sys.exit("SKILL.md frontmatter must start with name: " + NAME)
    return v


def build_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(SKILL.rglob("*")):
            if p.is_file() and not (set(p.parts) & SKIP) and p.suffix != ".pyc":
                info = zipfile.ZipInfo(str(p.relative_to(ROOT)), date_time=(1980, 1, 1, 0, 0, 0))
                info.external_attr = (0o755 if p.parent.name == "scripts" else 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, p.read_bytes())
    return buf.getvalue()


def main(argv):
    v = version_ok()
    data = build_zip()
    targets = [DIST / f"{NAME}.zip", DIST / f"{NAME}.skill"]
    if "--check" in argv:
        stale = [t.name for t in targets if not t.exists() or t.read_bytes() != data]
        if stale:
            sys.exit(f"dist is stale: {', '.join(stale)}. Run python3 tools/build.py and commit.")
        print(f"ok: {NAME} {v}, dist matches source")
        return 0
    DIST.mkdir(exist_ok=True)
    for t in targets:
        t.write_bytes(data)
    print(f"built {NAME} {v}: {', '.join(str(t.relative_to(ROOT)) for t in targets)} ({len(data):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
