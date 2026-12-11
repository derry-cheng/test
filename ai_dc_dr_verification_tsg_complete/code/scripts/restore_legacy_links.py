"""Restore read-only legacy result aliases without copying archived data."""
from pathlib import Path
import os
P=Path(__file__).resolve().parents[2]
def main():
    made=0
    for target in sorted((P/'results/legacy').glob('*/results')):
        alias=P/'experiments'/target.parent.name/'results'
        if not alias.exists() and not alias.is_symlink():
            alias.parent.mkdir(parents=True,exist_ok=True)
            alias.symlink_to(os.path.relpath(target,alias.parent),target_is_directory=True);made+=1
    print(f'Legacy result aliases available; created {made}.')
if __name__=='__main__':main()
