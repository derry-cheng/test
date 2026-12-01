#!/usr/bin/env python3
"""Full AC verification for the matched component controls."""
from pathlib import Path
import importlib.util
import sys
P=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('matched_ac_source',P/'experiments/exp48_unified_ac/run.py');ac=importlib.util.module_from_spec(spec);sys.modules[spec.name]=ac;spec.loader.exec_module(ac)
ac.HERE=H;ac.O=P/'results/exp53_matched_ac';ac.O.mkdir(exist_ok=True)
if __name__=='__main__':
    ac.freeze();ac.solve(4)
