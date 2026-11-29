"""Check newly installed or updated PI components using a persistent snapshot."""

import argparse
import contextlib
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
from types import SimpleNamespace

from path_audit import PLUGIN_ID, linked, scan, wechat


VALID_PLUGIN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,160}")


def file_stamp(file):
    info = file.stat()
    return [info.st_mtime_ns, info.st_size]


def inventory(data_root, skills):
    plugins = data_root / "plugins"
    targets = {}
    registry = json.loads((plugins / "registry.json").read_text(encoding="utf-8-sig"))
    for entry in registry:
        plugin_id = entry.get("id", "")
        if not VALID_PLUGIN_ID.fullmatch(plugin_id):
            continue
        directory = plugins / "installed" / plugin_id
        manifest = directory / "manifest.json"
        if manifest.is_file() and not linked(directory) and not linked(manifest):
            targets[f"plugin:{plugin_id}"] = (directory, [entry.get("version"), entry.get("updatedAt"), file_stamp(manifest)])
    for directory in sorted(skills.iterdir()):
        entry = directory / "SKILL.md"
        if entry.is_file() and not linked(directory) and not linked(entry):
            targets[f"skill:{directory.name}"] = (directory, file_stamp(entry))
    mcp = data_root / "agent-capabilities" / "mcp.json"
    if mcp.is_file() and not linked(mcp):
        # Wait for the settings writer to finish before marking a change checked.
        json.loads(mcp.read_text(encoding="utf-8-sig"))
        targets["mcp"] = (mcp, file_stamp(mcp))
    return targets


def write_json(path, data):
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    staged.replace(path)


def run(data_root, skills, state):
    targets = inventory(data_root, skills)
    state.mkdir(parents=True, exist_ok=True)
    snapshot = state / "snapshot.json"
    before = json.loads(snapshot.read_text(encoding="utf-8")) if snapshot.exists() else {}
    results = {}
    previous = state / "report.json"
    if previous.exists():
        results = json.loads(previous.read_text(encoding="utf-8"))
    updated = {}
    for key, (target, stamp) in targets.items():
        updated[key] = stamp
        if before.get(key) == stamp:
            continue
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            scan(target)
            if key == f"plugin:{PLUGIN_ID}":
                try:
                    wechat(SimpleNamespace(data_root=str(data_root), user_home=str(Path.home()), action="check"))
                except (ValueError, OSError) as error:
                    print(f"WeChat rule unavailable ({type(error).__name__})")
        results[key] = {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "findings": output.getvalue().splitlines(),
        }
        print(f"Checked {key}")
    results = {key: results[key] for key in updated if key in results}
    if before != updated or not snapshot.exists():
        write_json(previous, results)
        write_json(snapshot, updated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--skills", required=True, type=Path)
    parser.add_argument("--state", required=True, type=Path)
    args = parser.parse_args()
    try:
        run(args.data_root, args.skills, args.state)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Install path audit could not run ({type(error).__name__})\n")


if __name__ == "__main__":
    main()
