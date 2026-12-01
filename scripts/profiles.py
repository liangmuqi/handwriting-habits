"""Store and retrieve separate, versioned handwriting profiles."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from assemble import assemble

IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
REVISION = re.compile(r"[0-9]{4,}\Z")
DEFAULT_ROOT = Path("work/handwriting-profiles")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def author_directory(root, writer_id):
    if not IDENTIFIER.fullmatch(writer_id):
        raise ValueError("Writer ID must use lowercase letters, digits, underscores or hyphens")
    return Path(root).resolve() / writer_id


def revision_names(author):
    revisions = author / "revisions"
    if not revisions.exists():
        return []
    return sorted(
        (path.name for path in revisions.iterdir() if path.is_dir() and REVISION.fullmatch(path.name)),
        key=int,
    )


def validate_bundle(source, writer_id):
    source = Path(source).resolve()
    if not (source / "profile.md").is_file():
        raise ValueError("The profile bundle needs profile.md")
    symbols = read_json(source / "symbols.json")
    if symbols["profile_id"] != writer_id:
        raise ValueError("The symbols profile_id must match the selected writer ID")
    if symbols["source_type"] not in ("real", "synthetic"):
        raise ValueError("Record the sample source as real or synthetic")
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Use local copies instead of symbolic links: {path}")
    for sample, relative in symbols["samples"].items():
        path = Path(relative)
        resolved = (source / path).resolve()
        if path.is_absolute() or not resolved.is_relative_to(source):
            raise ValueError(f"Sample {sample} must stay inside its profile bundle")
        if not resolved.is_file():
            raise ValueError(f"Missing sample {sample}: {relative}")
    assemble(symbols, {
        "profile_id": writer_id, "text": "校验", "lines": None,
        "selections": [], "applications": [],
    })
    return symbols


def file_hashes(directory):
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*")) if path.is_file() and path != directory / "archive.json"
    }


def open_profile(root, writer_id, revision=None):
    author = author_directory(root, writer_id)
    names = revision_names(author)
    if not names:
        raise FileNotFoundError(f"No saved profile for {writer_id}")
    revision = revision or names[-1]
    if revision not in names:
        raise ValueError(f"Unknown revision {revision!r} for {writer_id}")
    folder = author / "revisions" / revision
    record = read_json(folder / "archive.json")
    if record["writer_id"] != writer_id or record["revision"] != revision:
        raise ValueError("Archive metadata does not match its author and revision")
    return {
        "writer_id": writer_id, "name": record["name"], "revision": revision,
        "saved_at": record["saved_at"], "note": record["note"],
        "directory": str(folder), "symbols": str(folder / "symbols.json"),
        "profile": str(folder / "profile.md"),
        "glyphs": record["glyphs"], "habits": record["habits"], "samples": record["samples"],
    }


def list_profiles(root):
    root = Path(root)
    if not root.exists():
        return []
    return [
        open_profile(root, folder.name)
        for folder in sorted(root.iterdir())
        if folder.is_dir() and IDENTIFIER.fullmatch(folder.name) and revision_names(folder)
    ]


def check_profile(root, writer_id, revision=None):
    record = open_profile(root, writer_id, revision)
    folder = Path(record["directory"])
    validate_bundle(folder, writer_id)
    if read_json(folder / "archive.json")["files"] != file_hashes(folder):
        raise ValueError("Saved profile files changed after archiving")
    return {**record, "verified": True}


def save_profile(source, root, writer_id, name=None, note=""):
    source = Path(source).resolve()
    root = Path(root).resolve()
    author = author_directory(root, writer_id)
    if root.is_relative_to(source):
        raise ValueError("The archive root must be outside the source bundle")
    symbols = validate_bundle(source, writer_id)
    names = revision_names(author)
    revision = f"{int(names[-1]) + 1:04d}" if names else "0001"
    previous = open_profile(root, writer_id) if names else None
    display_name = name if name is not None else previous["name"] if previous else writer_id
    if not display_name.strip():
        raise ValueError("The display name must not be empty")
    revisions = author / "revisions"
    revisions.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".saving-", dir=author) as staging:
        snapshot = Path(staging) / "snapshot"
        shutil.copytree(source, snapshot, ignore=shutil.ignore_patterns("archive.json"))
        record = {
            "format": "handwriting-profile-archive-v1",
            "writer_id": writer_id, "name": display_name, "revision": revision,
            "saved_at": datetime.now(timezone.utc).isoformat(), "note": note,
            "glyphs": len(symbols["glyphs"]), "habits": len(symbols["habits"]),
            "samples": len(symbols["samples"]), "files": file_hashes(snapshot),
        }
        (snapshot / "archive.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        snapshot.rename(revisions / revision)
    return open_profile(root, writer_id, revision)


def checkout(root, writer_id, destination, revision=None):
    record = check_profile(root, writer_id, revision)
    source = Path(record["directory"])
    destination = Path(destination).resolve()
    root = Path(root).resolve()
    if destination.is_relative_to(root):
        parts = destination.relative_to(root).parts
        if len(parts) >= 2 and parts[1] == "revisions":
            raise ValueError("The working copy must be outside saved revision directories")
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("archive.json"))
    return {**record, "working_copy": str(destination)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    for action in ("show", "check", "checkout"):
        command = actions.add_parser(action)
        command.add_argument("writer_id")
        command.add_argument("--revision")
        if action == "checkout":
            command.add_argument("--out", type=Path, required=True)
    save = actions.add_parser("save")
    save.add_argument("source", type=Path)
    save.add_argument("--id", dest="writer_id", required=True)
    save.add_argument("--name")
    save.add_argument("--note", default="")
    args = parser.parse_args()
    if args.action == "list":
        result = list_profiles(args.root)
    elif args.action == "save":
        result = save_profile(args.source, args.root, args.writer_id, args.name, args.note)
    elif args.action == "checkout":
        result = checkout(args.root, args.writer_id, args.out, args.revision)
    elif args.action == "check":
        result = check_profile(args.root, args.writer_id, args.revision)
    else:
        result = open_profile(args.root, args.writer_id, args.revision)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
