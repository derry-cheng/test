"""Archive restoration preserves evidence and rejects unsafe or altered bytes."""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "code/scripts/restore_compact_artifacts.py"
_SPEC = importlib.util.spec_from_file_location("compact_artifact_restore", _SCRIPT)
_RESTORE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_RESTORE)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_record(name: str, data: bytes) -> dict:
    return dict(path=name, bytes=len(data), sha256=digest(data))


def make_bundle(root: Path, members=None) -> dict:
    files = [("results/a.npz", b"first NPZ bytes"), ("results/b.npz", b"second NPZ bytes")]
    expected = [file_record(name, data) for name, data in files]
    if members is None:
        members = [(name, data, tarfile.REGTYPE) for name, data in files]
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as archive:
        for name, data, kind in members:
            info = tarfile.TarInfo(name)
            info.type = kind
            info.size = len(data) if kind == tarfile.REGTYPE else 0
            info.linkname = "../../outside" if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE) else ""
            archive.addfile(info, io.BytesIO(data) if kind == tarfile.REGTYPE else None)
    compressed = gzip.compress(raw.getvalue(), mtime=0)
    path = root / "artifacts/bundle.tar.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(compressed)
    return dict(format="tar.gz", archive="artifacts/bundle.tar.gz",
                archive_bytes=len(compressed), archive_sha256=digest(compressed), members=expected)


def write_manifest(root: Path, bundle=None, artifacts=None) -> None:
    path = root / "artifacts/compact_results.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    manifest = dict(version="lossless-generated-csv-v1", artifacts=artifacts or [])
    if bundle is not None:
        manifest["bundles"] = [bundle]
    path.write_text(json.dumps(manifest))


def test_legacy_gzip_and_bundle_roundtrip_are_byte_exact_and_idempotent(tmp_path):
    bundle = make_bundle(tmp_path)
    data = b"id,value\r\n1,2.000\r\n"
    compressed = gzip.compress(data, mtime=0)
    (tmp_path / "artifacts/table.csv.gz").write_bytes(compressed)
    entry = dict(file_record("results/table.csv", data), archive="artifacts/table.csv.gz",
                 archive_bytes=len(compressed), archive_sha256=digest(compressed))
    write_manifest(tmp_path, bundle, [entry])
    first = _RESTORE.restore(tmp_path)
    assert first["restored"] == 3 and first["files_checked"] == 3
    for item in [entry] + bundle["members"]:
        restored = (tmp_path / item["path"]).read_bytes()
        assert len(restored) == item["bytes"] and digest(restored) == item["sha256"]
    assert _RESTORE.restore(tmp_path)["restored"] == 0
    write_manifest(tmp_path, artifacts=[entry])
    legacy = _RESTORE.restore(tmp_path)
    assert legacy["artifacts_checked"] == 1 and legacy["bundles_checked"] == 0


@pytest.mark.parametrize("corruption", ["compressed_hash", "member_hash", "duplicate", "missing", "extra", "traversal"])
def test_bad_bundle_never_publishes_partial_members(tmp_path, corruption):
    members = [("results/a.npz", b"first NPZ bytes", tarfile.REGTYPE),
               ("results/b.npz", b"second NPZ bytes", tarfile.REGTYPE)]
    if corruption == "duplicate":
        members.append(members[0])
    elif corruption == "missing":
        members.pop()
    elif corruption == "extra":
        members.append(("results/c.npz", b"extra", tarfile.REGTYPE))
    elif corruption == "traversal":
        members.append(("../escape.npz", b"unsafe", tarfile.REGTYPE))
    bundle = make_bundle(tmp_path, members)
    if corruption == "compressed_hash":
        path = tmp_path / bundle["archive"]
        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)
    elif corruption == "member_hash":
        bundle["members"][1]["sha256"] = "0" * 64
    write_manifest(tmp_path, bundle)
    with pytest.raises(ValueError):
        _RESTORE.restore(tmp_path)
    assert not (tmp_path / "results").exists()


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.DIRTYPE])
def test_bundle_accepts_only_regular_files(tmp_path, kind):
    bundle = make_bundle(tmp_path, [("results/a.npz", b"", kind)])
    write_manifest(tmp_path, bundle)
    with pytest.raises(ValueError, match="regular file"):
        _RESTORE.restore(tmp_path)
    assert not (tmp_path / "results").exists()


def test_existing_changed_result_is_preserved_and_other_members_stay_absent(tmp_path):
    bundle = make_bundle(tmp_path)
    write_manifest(tmp_path, bundle)
    target = tmp_path / "results/a.npz"
    target.parent.mkdir()
    target.write_bytes(b"local result must survive")
    with pytest.raises(ValueError, match="refusing to replace"):
        _RESTORE.restore(tmp_path)
    assert target.read_bytes() == b"local result must survive"
    assert not (tmp_path / "results/b.npz").exists()


@pytest.mark.parametrize("field", ["archive", "member_path"])
def test_manifest_cannot_address_outside_project(tmp_path, field):
    bundle = make_bundle(tmp_path)
    if field == "archive":
        bundle["archive"] = "../outside.tar.gz"
    else:
        bundle["members"][0]["path"] = "/outside.npz"
    write_manifest(tmp_path, bundle)
    with pytest.raises(ValueError, match="Unsafe"):
        _RESTORE.restore(tmp_path)


def test_restoration_refuses_existing_symbolic_link_parent(tmp_path):
    bundle = make_bundle(tmp_path)
    write_manifest(tmp_path, bundle)
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "results").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="symbolic link"):
        _RESTORE.restore(tmp_path)
    assert not list(outside.iterdir())
