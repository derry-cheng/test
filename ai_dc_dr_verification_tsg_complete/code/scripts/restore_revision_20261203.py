#!/usr/bin/env python3
"""Validate the recovered checkpoint and restore losslessly archived CSV files."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import lzma
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
MANIFEST = PROJECT / "reports/revision_20261203/submission_manifest.json"


def checked_path(relative: str) -> Path:
    path = (PROJECT / relative).resolve()
    if not path.is_relative_to(PROJECT):
        raise ValueError(f"Path outside project: {relative}")
    return path


def check_bytes(data: bytes, size: int, digest: str, label: str) -> None:
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Checksum or byte-count mismatch: {label}")


def check_csv(data: bytes, rows: int, columns: int, label: str) -> None:
    records = list(csv.reader(io.StringIO(data.decode("utf-8"))))
    if len(records) != rows + 1 or any(len(row) != columns for row in records):
        raise ValueError(f"CSV dimensions differ: {label}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Validate without writing CSV files")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for item in manifest["preserved_files"]:
        data = checked_path(item["path"]).read_bytes()
        check_bytes(data, item["bytes"], item["sha256"], item["path"])
        if "data_rows" in item:
            check_csv(data, item["data_rows"], item["columns"], item["path"])
    pending = []
    for item in manifest["compressed_files"]:
        data = checked_path(item["path"]).read_bytes()
        check_bytes(data, item["bytes"], item["sha256"], item["path"])
        unpacker = lzma.LZMADecompressor(memlimit=256 * 1024 * 1024)
        raw = unpacker.decompress(data, max_length=item["restored_bytes"] + 1)
        if not unpacker.eof or unpacker.unused_data:
            raise ValueError(f"Incomplete or concatenated XZ stream: {item['path']}")
        check_bytes(raw, item["restored_bytes"], item["restored_sha256"], item["restored_path"])
        check_csv(raw, item["data_rows"], item["columns"], item["restored_path"])
        target = checked_path(item["restored_path"])
        if target.exists():
            check_bytes(target.read_bytes(), item["restored_bytes"], item["restored_sha256"], str(target))
        else:
            pending.append((target, raw))
    if not args.check_only:
        for target, raw in pending:
            target.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive creation never overwrites an existing result, even on a race.
            with target.open("xb") as stream:
                stream.write(raw)
            print(f"Restored {target.relative_to(PROJECT)}")
    print("Validated 10 preserved artifacts; this check does not run numerical experiments.")


if __name__ == "__main__":
    main()
