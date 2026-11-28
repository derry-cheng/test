#!/usr/bin/env python3
"""Build deterministic storage archives for frozen Exp37--39 evidence only."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CSV_PATHS = (
    "experiments/exp38_conditional_queue/results/service_curves/window14/pending_job_curves.csv",
    "experiments/exp38_conditional_queue/results/service_curves/window28/pending_job_curves.csv",
    "experiments/exp39_full_horizon_ac/results/ac_cell_results.csv",
    "experiments/exp39_full_horizon_ac/results/common_domain_manifest.csv",
)
BUNDLE_ROOTS = {
    "exp37_npz.tar.gz": "experiments/exp37_capacity_quotation",
    "exp39_npz.tar.gz": "experiments/exp39_full_horizon_ac",
}


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def record(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Packaging source must be a regular file: {path}")
    return dict(path=path.relative_to(ROOT).as_posix(),
                bytes=path.stat().st_size, sha256=sha(path))


def publish_archive(temporary: Path, archive: Path) -> None:
    if archive.exists():
        if archive.stat().st_size != temporary.stat().st_size or sha(archive) != sha(temporary):
            raise ValueError(f"Existing immutable archive differs: {archive}")
        temporary.unlink()
    else:
        temporary.replace(archive)


def gzip_file(path: Path) -> dict:
    entry = record(path)
    archive = path.with_suffix(path.suffix + ".gz")
    fd, name = tempfile.mkstemp(prefix=".package-", suffix=".tmp", dir=archive.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        with temporary.open("wb") as raw, gzip.GzipFile(
                filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as output:
            with path.open("rb") as source:
                shutil.copyfileobj(source, output, 1024 * 1024)
        if record(path) != entry:
            raise ValueError(f"Source changed during compression: {path}")
        publish_archive(temporary, archive)
    finally:
        temporary.unlink(missing_ok=True)
    return dict(entry, archive=archive.relative_to(ROOT).as_posix(),
                archive_bytes=archive.stat().st_size, archive_sha256=sha(archive))


def tar_bundle(name: str, directory: str) -> dict:
    paths = sorted((ROOT / directory).rglob("*.npz"))
    if not paths:
        raise ValueError(f"No frozen NPZ members in {directory}")
    members = [record(path) for path in paths]
    archive = ROOT / "artifacts/nov29" / name
    archive.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".package-", suffix=".tmp", dir=archive.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with temporary.open("wb") as raw, gzip.GzipFile(
                filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as tar:
                for path, entry in zip(paths, members, strict=True):
                    info = tarfile.TarInfo(entry["path"])
                    info.size = entry["bytes"]
                    info.mode = 0o644
                    info.uid = info.gid = info.mtime = 0
                    info.uname = info.gname = ""
                    with path.open("rb") as source:
                        tar.addfile(info, source)
                    if record(path) != entry:
                        raise ValueError(f"Source changed during packing: {path}")
        publish_archive(temporary, archive)
    finally:
        temporary.unlink(missing_ok=True)
    return dict(format="tar.gz", archive=archive.relative_to(ROOT).as_posix(),
                archive_bytes=archive.stat().st_size, archive_sha256=sha(archive),
                members=members)


def upsert(entries: list, entry: dict, key: str) -> None:
    matches = [value for value in entries if value[key] == entry[key]]
    if matches:
        if len(matches) != 1 or matches[0] != entry:
            raise ValueError(f"Existing storage manifest entry differs: {entry[key]}")
    else:
        entries.append(entry)


def main() -> None:
    path = ROOT / "artifacts/compact_results.json"
    manifest = json.loads(path.read_text())
    original_entries = [dict(entry) for entry in manifest["artifacts"]]
    for name in CSV_PATHS:
        upsert(manifest["artifacts"], gzip_file(ROOT / name), "path")
    bundles = manifest.setdefault("bundles", [])
    for name, directory in BUNDLE_ROOTS.items():
        upsert(bundles, tar_bundle(name, directory), "archive")
    assert manifest["artifacts"][:len(original_entries)] == original_entries
    manifest["version"] = "lossless-generated-artifacts-v2"
    manifest["scope"] = (
        "Storage-only packaging. Legacy per-file gzip entries remain compatible; "
        "deterministic tar.gz bundles retain every member path, byte count and SHA-256. "
        "All original uncompressed bytes, scientific manifests and evidence domains are unchanged.")
    payload = (json.dumps(manifest, indent=2) + "\n").encode()
    temporary = path.with_name(".compact_results.json.tmp")
    temporary.write_bytes(payload)
    temporary.replace(path)
    print(json.dumps(dict(gzip_files=len(manifest["artifacts"]), bundles=len(bundles),
                          bundled_files=sum(len(x["members"]) for x in bundles),
                          original_files_removed=0), indent=2))


if __name__ == "__main__":
    main()
