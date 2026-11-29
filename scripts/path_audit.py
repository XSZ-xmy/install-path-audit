"""Inspect local path assumptions and repair the known WeChat Bot mismatch."""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from uuid import uuid4


PLUGIN_ID = "io.github.xideadev.pi-wechatbot"
VERSION = "1.4.0"
OLD = b'path.join(os.homedir(), ".pi-desktop", "sessions")'
RULES = {
    Path("main.js"): (b"const sessionsDir = ", 3),
    Path("lib/session-watcher.js"): (b"this.sessionsDir = ", 4),
}
SOURCE = {".js", ".cjs", ".mjs", ".ts", ".py", ".ps1", ".sh", ".json", ".yaml", ".yml", ".toml", ".md"}
SKIP = {".git", "node_modules", ".venv", "credentials", "secrets", "sessions", "logs", "backups"}
PATTERNS = {
    "windows-user-path": re.compile(r"[a-z]:[\\/]+Users[\\/]+", re.I),
    "system-drive-path": re.compile(r"\bC:[\\/]", re.I),
    "legacy-pi-directory": re.compile(r"\.pi-desktop(?=[\s'\"\\/]|$)", re.I),
    "posix-user-path": re.compile(r"(?:/home/|/Users/)[\w.-]+/"),
}


def linked(path):
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def scan(path):
    if not path.exists() or linked(path):
        raise ValueError("Scan target must be an existing regular file or directory")
    if path.is_file():
        candidates = [path]
    else:
        candidates = []
        for folder, dirs, files in os.walk(path, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP and not linked(Path(folder) / d))
            candidates.extend(Path(folder) / name for name in sorted(files))
    count = 0
    for file in candidates:
        if file.suffix.lower() not in SOURCE or file.name.lower().startswith((".env", "credentials", "secrets", "context_token")):
            continue
        info = file.lstat()
        if not stat.S_ISREG(info.st_mode) or linked(file) or info.st_size > 1024 * 1024:
            continue
        count += 1
        for number, line in enumerate(file.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for kind, pattern in PATTERNS.items():
                if pattern.search(line):
                    print(f"{file}:{number}: {kind}")
    print(f"Scanned {count} files. Matches are candidates for review.")


def require_plain(path, directory=False):
    for part in (path, *path.parents):
        if linked(part):
            raise ValueError(f"Linked path is outside the supported layout: {part}")
    if not (path.is_dir() if directory else path.is_file()):
        raise ValueError(f"Unexpected file type: {path}")


def wechat_paths(data_root):
    plugin = data_root / "plugins" / "installed" / PLUGIN_ID
    manifest = plugin / "manifest.json"
    require_plain(manifest)
    metadata = json.loads(manifest.read_bytes())
    if metadata.get("id") != PLUGIN_ID or metadata.get("version") != VERSION:
        raise ValueError(f"Rule only supports {PLUGIN_ID} {VERSION}")
    originals, replacements = {}, {}
    statuses = set()
    for relative, (prefix, depth) in RULES.items():
        target = plugin / relative
        require_plain(target)
        content = target.read_bytes()
        old = prefix + OLD + b";"
        new = prefix + b'path.join(__dirname, ' + b'"..", ' * depth + b'"sessions");'
        if content.count(old) == 1 and new not in content:
            statuses.add("legacy")
            originals[relative] = content
            replacements[relative] = content.replace(old, new, 1)
        elif content.count(new) == 1 and old not in content:
            statuses.add("fixed")
            originals[relative] = content.replace(new, old, 1)
            replacements[relative] = content
        else:
            raise ValueError(f"Unexpected source at {target}")
    if len(statuses) != 1:
        raise ValueError("The two source files disagree. Inspect the current installation before editing.")
    return plugin, statuses.pop(), originals, replacements


def replace_files(plugin, before, after):
    staged = {}
    updated = []
    try:
        for relative, content in after.items():
            target = plugin / relative
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".path-audit-", delete=False) as handle:
                staged[relative] = Path(handle.name)
                handle.write(content)
            staged[relative].chmod(stat.S_IMODE(target.stat().st_mode))
        if any((plugin / relative).read_bytes() != content for relative, content in before.items()):
            raise ValueError("Source changed during the operation. Retry after stopping the updater.")
        for relative, temp in staged.items():
            temp.replace(plugin / relative)
            updated.append(relative)
    except Exception:
        for relative in reversed(updated):
            target = plugin / relative
            if target.read_bytes() == after[relative]:
                with staged[relative].open("xb") as handle:
                    handle.write(before[relative])
                staged[relative].replace(target)
        raise
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)


def wechat(args):
    if not args.data_root:
        raise ValueError("Set PI_DESKTOP_DATA_DIR or pass --data-root")
    root = Path(os.path.abspath(args.data_root))
    expected = root / "sessions"
    legacy = Path(args.user_home).expanduser() / ".pi-desktop" / "sessions"
    plugin, status, originals, replacements = wechat_paths(root)
    mismatch = expected.is_dir() and not os.path.lexists(legacy)
    print(f"Source: {status}\nPI sessions: {expected} (directory={expected.is_dir()})\nLegacy sessions: {legacy} (exists={os.path.lexists(legacy)})")
    if args.action == "check":
        print("Confirmed mismatch" if status == "legacy" and mismatch else "No confirmed mismatch under this rule")
        return
    if args.action == "apply":
        if status == "fixed":
            print("Already repaired")
            return
        if not mismatch:
            raise ValueError("The legacy directory must be absent and the PI sessions directory must exist")
        backup_root = root / "plugins" / "backups"
        require_plain(backup_root, directory=True)
        backup_root = backup_root / "install-path-audit"
        backup_root.mkdir(exist_ok=True)
        require_plain(backup_root, directory=True)
        backup = backup_root / uuid4().hex
        backup.mkdir()
        for relative, content in originals.items():
            destination = backup / relative
            destination.parent.mkdir(exist_ok=True)
            destination.write_bytes(content)
        print(f"Backup: {backup}", flush=True)
        replace_files(plugin, originals, replacements)
        if wechat_paths(root)[1] != "fixed":
            raise ValueError("Could not verify patched source")
        print("Applied and verified both path replacements")
    else:
        if not args.backup or status != "fixed":
            raise ValueError("Rollback requires --backup and a matching repaired installation")
        backup = Path(os.path.abspath(args.backup))
        if backup.parent != root / "plugins" / "backups" / "install-path-audit":
            raise ValueError("Select a backup produced for this data root")
        for relative, expected_content in originals.items():
            old_file = backup / relative
            require_plain(old_file)
            if old_file.read_bytes() != expected_content:
                raise ValueError(f"Backup differs from the original for the current installation: {relative}")
        replace_files(plugin, replacements, originals)
        if wechat_paths(root)[1] != "legacy":
            raise ValueError("Could not verify restored source")
        print("Restored both original files")


def post_install(args):
    scan(args.target)
    if not args.data_root:
        if args.fix_known:
            raise ValueError("Set PI_DESKTOP_DATA_DIR or pass --data-root before requesting repairs")
        return
    target = Path(os.path.abspath(args.target))
    installed = Path(os.path.abspath(args.data_root)) / "plugins" / "installed" / PLUGIN_ID
    if target == installed:
        args.action = "apply" if args.fix_known else "check"
        args.backup = None
        wechat(args)
    else:
        print("No automatic repair rule for this target")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generic = commands.add_parser("scan")
    generic.add_argument("target", type=Path)
    bot = commands.add_parser("wechat")
    post = commands.add_parser("post-install", help="Scan the installed target and run matching rules")
    post.add_argument("target", type=Path)
    post.add_argument("--fix-known", action="store_true", help="Apply an eligible repair rule")
    post.add_argument("--data-root", default=os.getenv("PI_DESKTOP_DATA_DIR"))
    post.add_argument("--user-home", default=str(Path.home()))
    bot.add_argument("action", choices=("check", "apply", "rollback"))
    bot.add_argument("--data-root", default=os.getenv("PI_DESKTOP_DATA_DIR"))
    bot.add_argument("--user-home", default=str(Path.home()))
    bot.add_argument("--backup")
    args = parser.parse_args()
    try:
        if args.command == "scan":
            scan(args.target)
        elif args.command == "post-install":
            post_install(args)
        else:
            wechat(args)
    except (ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
