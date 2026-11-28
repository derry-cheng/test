#!/usr/bin/env python3
"""Restore byte-identical result files from checked gzip and tar.gz archives."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tarfile
import tempfile


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def safe_path(root: Path, name: str) -> Path:
    """Require a canonical project-relative POSIX path without link traversal."""
    if (not isinstance(name, str) or not name or '\\' in name or '\x00' in name
            or ':' in name or PurePosixPath(name).is_absolute()
            or any(part in ('', '.', '..') for part in name.split('/'))):
        raise ValueError(f'Unsafe compact artifact path: {name!r}')
    path = root
    for part in name.split('/'):
        path = path / part
        if path.is_symlink():
            raise ValueError(f'Compact artifact path traverses a symbolic link: {name}')
    if not path.resolve().is_relative_to(root):
        raise ValueError(f'Compact artifact path escapes the project: {name}')
    return path


def validate_file_record(entry: dict) -> None:
    if not isinstance(entry.get('bytes'), int) or entry['bytes'] < 0:
        raise ValueError(f'Invalid uncompressed byte count: {entry.get("path")}')
    digest = entry.get('sha256', '')
    if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError(f'Invalid uncompressed hash: {entry.get("path")}')


def verify_existing(root: Path, entry: dict) -> bool:
    target = safe_path(root, entry['path'])
    if not target.exists():
        return False
    if (not target.is_file() or target.stat().st_size != entry['bytes']
            or sha256(target) != entry['sha256']):
        raise ValueError(f'Existing result has changed; refusing to replace it: {entry["path"]}')
    return True


def verify_archive(root: Path, entry: dict) -> Path:
    source = safe_path(root, entry['archive'])
    if (not source.is_file() or source.stat().st_size != entry['archive_bytes']
            or sha256(source) != entry['archive_sha256']):
        raise ValueError(f'Compressed source hash/size mismatch: {entry["archive"]}')
    return source


def copy_checked(stream, target: Path, entry: dict) -> None:
    """Bound expansion by the declared size, then verify every output byte."""
    digest = hashlib.sha256()
    size = 0
    with target.open('xb') as output:
        while True:
            block = stream.read(min(1024 * 1024, entry['bytes'] - size + 1))
            if not block:
                break
            size += len(block)
            if size > entry['bytes']:
                raise ValueError(f'Restored file exceeds declared size: {entry["path"]}')
            digest.update(block)
            output.write(block)
    if digest.hexdigest() != entry['sha256'] or size != entry['bytes']:
        raise ValueError(f'Restored source hash/size mismatch: {entry["path"]}')


def publish(root: Path, staged: Path, entry: dict) -> bool:
    """Atomically create a complete file, without replacing an existing file."""
    if verify_existing(root, entry):
        return False
    target = safe_path(root, entry['path'])
    target.parent.mkdir(parents=True, exist_ok=True)
    safe_path(root, entry['path'])
    staged.chmod(0o644)
    try:
        os.link(staged, target)
    except FileExistsError:
        # A concurrent restorer may have published the same verified bytes.
        verify_existing(root, entry)
        return False
    return True


def restore_gzip(root: Path, entry: dict) -> int:
    source = verify_archive(root, entry)
    if verify_existing(root, entry):
        return 0
    with tempfile.TemporaryDirectory(prefix='.compact-restore-', dir=root) as stage:
        staged = Path(stage) / 'file'
        with gzip.open(source, 'rb') as compressed:
            copy_checked(compressed, staged, entry)
        return int(publish(root, staged, entry))


def restore_bundle(root: Path, bundle: dict) -> int:
    source = verify_archive(root, bundle)
    if bundle.get('format') != 'tar.gz':
        raise ValueError(f'Unsupported compact bundle format: {bundle.get("format")}')
    expected = {entry['path']: entry for entry in bundle['members']}
    if len(expected) != len(bundle['members']):
        raise ValueError('Duplicate bundle member in manifest')
    seen = set()
    staged_members = []
    with tempfile.TemporaryDirectory(prefix='.compact-restore-', dir=root) as stage:
        with tarfile.open(source, 'r:gz') as archive:
            for member in archive:
                safe_path(root, member.name)
                if member.name in seen:
                    raise ValueError(f'Duplicate archive member: {member.name}')
                seen.add(member.name)
                if member.name not in expected:
                    raise ValueError(f'Unexpected archive member: {member.name}')
                if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE):
                    raise ValueError(f'Archive member is not a regular file: {member.name}')
                entry = expected[member.name]
                if member.size != entry['bytes']:
                    raise ValueError(f'Archive member size mismatch: {member.name}')
                staged = Path(stage) / str(len(staged_members))
                stream = archive.extractfile(member)
                if stream is None:
                    raise ValueError(f'Unreadable archive member: {member.name}')
                with stream:
                    copy_checked(stream, staged, entry)
                staged_members.append((staged, entry))
        if seen != set(expected):
            raise ValueError(f'Missing archive members: {sorted(set(expected) - seen)}')
        # No target is published before the complete member set and hashes pass.
        return sum(int(publish(root, staged, entry)) for staged, entry in staged_members)


def restore(root: Path) -> dict:
    root = root.resolve()
    manifest = json.loads(safe_path(root, 'artifacts/compact_results.json').read_text())
    artifacts = manifest.get('artifacts', [])
    bundles = manifest.get('bundles', [])
    entries = list(artifacts)
    archives = set()
    for item in list(artifacts) + list(bundles):
        safe_path(root, item['archive'])
        if item['archive'] in archives:
            raise ValueError(f'Duplicate archive path: {item["archive"]}')
        archives.add(item['archive'])
    for bundle in bundles:
        entries.extend(bundle['members'])
    targets = set()
    for entry in entries:
        validate_file_record(entry)
        safe_path(root, entry['path'])
        if entry['path'] in targets or entry['path'] in archives:
            raise ValueError(f'Duplicate or colliding restoration path: {entry["path"]}')
        targets.add(entry['path'])
        verify_existing(root, entry)
    restored = sum(restore_gzip(root, entry) for entry in artifacts)
    restored += sum(restore_bundle(root, bundle) for bundle in bundles)
    return {'artifacts_checked': len(artifacts), 'bundles_checked': len(bundles),
            'bundle_members_checked': sum(len(b['members']) for b in bundles),
            'files_checked': len(entries), 'restored': restored,
            'all_uncompressed_hashes_verified': True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    print(json.dumps(restore(args.root), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
