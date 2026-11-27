#!/usr/bin/env python3
"""Restore byte-identical generated CSV artifacts from their tracked gzip copies."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def restore(root: Path) -> dict:
    root = root.resolve()
    manifest = json.loads((root / 'artifacts/compact_results.json').read_text())
    restored = 0
    for entry in manifest['artifacts']:
        source = (root / entry['archive']).resolve()
        target = (root / entry['path']).resolve()
        if not source.is_relative_to(root) or not target.is_relative_to(root):
            raise ValueError('Compact artifact path must remain inside the project')
        if sha256(source) != entry['archive_sha256']:
            raise ValueError(f'Compressed source hash mismatch: {entry["archive"]}')
        if target.exists():
            if sha256(target) != entry['sha256']:
                raise ValueError(f'Existing result has changed; refusing to replace it: {entry["path"]}')
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name('.' + target.name + '.restore.tmp')
        digest = hashlib.sha256()
        size = 0
        try:
            with gzip.open(source, 'rb') as compressed, temporary.open('wb') as output:
                for block in iter(lambda: compressed.read(1024 * 1024), b''):
                    digest.update(block)
                    output.write(block)
                    size += len(block)
            if digest.hexdigest() != entry['sha256'] or size != entry['bytes']:
                raise ValueError(f'Restored source hash/size mismatch: {entry["path"]}')
            temporary.replace(target)
            restored += 1
        finally:
            temporary.unlink(missing_ok=True)
    return {'artifacts_checked': len(manifest['artifacts']), 'restored': restored,
            'all_uncompressed_hashes_verified': True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    print(json.dumps(restore(args.root), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
