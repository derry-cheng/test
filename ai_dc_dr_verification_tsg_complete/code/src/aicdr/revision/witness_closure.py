"""Retain verified restricted-domain incumbents before outcomes are observed.

The feasible-set inclusion is exact: a fixed-site plan belongs to the spatial
model with the same tasks, resource calendar, budgets and external quantity.
Selecting the higher verified planning-policy margin is an incumbent update;
it neither solves the nonconvex AC problem globally nor changes an outcome.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

KEYS = ['day', 'queue_slots', 'regime', 'offered_quantity_mwh']

def retain_restricted_witnesses(planning: pd.DataFrame):
    if any(c.startswith('realized_') or c in {'settled','full_service','score_status'} for c in planning.columns):
        raise ValueError('Only pre-outcome planning rows are permitted')
    required = KEYS + ['method','commit_pre','planning_minimum_ac_margin_usd']
    if not set(required).issubset(planning.columns):
        raise ValueError('Planning schema is incomplete')
    out = planning.copy(deep=True)
    out['restricted_ac_witness_retained'] = False
    out['planning_witness_method'] = out['method']
    audit = []
    for key, group in planning.groupby(KEYS, dropna=False, sort=False):
        if len(group) != 2 or set(group.method) != {'Fixed','Spatial'}:
            raise ValueError('Exactly one fixed and spatial offer per external condition is required')
        fixed = group[group.method.eq('Fixed')].iloc[0]
        spatial = group[group.method.eq('Spatial')].iloc[0]
        index = group[group.method.eq('Spatial')].index[0]
        for field in ('input_sha256', 'actual_jobs', 'participant_site'):
            if field in group and pd.notna(fixed[field]) and pd.notna(spatial[field]) and fixed[field] != spatial[field]:
                raise ValueError('Restricted and expanded programs have different declared inputs')
        choose = bool(fixed.commit_pre) and (
            not bool(spatial.commit_pre) or
            float(fixed.planning_minimum_ac_margin_usd) > float(spatial.planning_minimum_ac_margin_usd) + 1e-8)
        if choose:
            # Reuse only the feasible witness. A restricted model's upper bound
            # cannot be copied into the expanded model.
            upper = spatial.get('objective_upper', np.nan)
            own_runtime = spatial.get('elapsed_seconds', np.nan)
            for column in planning.columns:
                out.loc[index, column] = fixed[column]
            out.loc[index, 'method'] = 'Spatial'
            out.loc[index, 'planning_witness_method'] = 'Fixed'
            out.loc[index, 'restricted_ac_witness_retained'] = True
            if 'objective_upper' in out:
                out.loc[index, 'objective_upper'] = upper
                lower = fixed.get('objective_lower', np.nan)
                gap = float(upper - lower) if pd.notna(upper) and pd.notna(lower) else np.nan
                if pd.notna(gap) and gap < -1e-6:
                    raise ArithmeticError('Expanded upper bound is below a verified restricted witness')
                out.loc[index, 'absolute_gap'] = max(0., gap) if pd.notna(gap) else np.nan
                out.loc[index, 'optimal'] = bool(pd.notna(gap) and gap <= 1e-7)
            if 'elapsed_seconds' in out:
                out.loc[index, 'elapsed_seconds'] = own_runtime
        audit.append(dict(zip(KEYS, key), restricted_witness_retained=choose,
                          fixed_precommit=bool(fixed.commit_pre),
                          original_spatial_precommit=bool(spatial.commit_pre),
                          closed_spatial_precommit=bool(out.loc[index,'commit_pre'])))
    return out, pd.DataFrame(audit)
