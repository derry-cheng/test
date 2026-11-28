#!/usr/bin/env python3
"""Evaluate saved full-horizon AC feasible points without changing any decision.

This retrospective diagnostic evaluates the native quadratic generator costs
and, separately, the original ten-segment dispatch cost approximation. It does
not call an optimizer or alter the frozen Exp33/37/39 inputs or results.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

for _key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
             "NUMEXPR_NUM_THREADS"):
    os.environ[_key] = "1"

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
EXP39 = ROOT / "experiments/exp39_full_horizon_ac/results"
EXP33 = ROOT / "experiments/exp33_spatial_contract/results/closing_joint"
EXP37 = ROOT / "experiments/exp37_capacity_quotation/results/closing_joint"
CELL = "day114_nominal_joint_spatial_risk"
DT_HOURS = 0.25
SEGMENTS = 10


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def native_cost(pg: np.ndarray, gencost: np.ndarray) -> float:
    """MATPOWER model-2 operating cost in USD/hour, excluding startup costs."""
    assert np.all(gencost[:, 0] == 2)
    return float(sum(np.polyval(row[4:4 + int(row[3])], power)
                     for row, power in zip(gencost, pg, strict=True)))


def pwl_cost(pg: np.ndarray, gen: np.ndarray, gencost: np.ndarray) -> float:
    """Same ten equal-width chord segments used by solve_n1_sced."""
    total = 0.0
    for power, unit, row in zip(pg, gen, gencost, strict=True):
        points = np.linspace(unit[9], unit[8], SEGMENTS + 1)
        assert points[0] - 1e-7 <= power <= points[-1] + 1e-7
        values = np.polyval(row[4:4 + int(row[3])], points)
        total += float(np.interp(power, points, values))
    return total


def single_row(path: Path, cell: str) -> pd.Series:
    frame = pd.read_csv(path)
    selected = frame[frame.cell == cell]
    assert len(selected) == 1
    return selected.iloc[0]


def main() -> None:
    source_paths = [
        EXP39 / "input_freeze.json", EXP39 / "summary.json",
        EXP39 / "independent_verification.json",
        EXP39 / "ac_cell_results.csv", EXP39 / "ac_witnesses.npz",
        EXP39 / "frozen_electrical_inputs.npz",
        EXP33 / "strict_closed_contract_results.csv",
        EXP37 / "strict_closed_contract_results.csv",
        EXP33 / "trajectories" / f"{CELL}_realized.npz",
        EXP37 / "trajectories" / f"{CELL}_capacity_25pct_realized.npz",
        ROOT / "code/src/aicdr/optimization.py",
        ROOT / "experiments/exp33_spatial_contract/network.py",
        ROOT / "experiments/exp39_full_horizon_ac/run.py",
    ]
    inputs_before = {str(p.relative_to(ROOT)): sha(p) for p in source_paths}
    freeze = json.loads((EXP39 / "input_freeze.json").read_text())
    summary = json.loads((EXP39 / "summary.json").read_text())
    independent = json.loads((EXP39 / "independent_verification.json").read_text())
    assert sha(EXP39 / "input_freeze.json") == summary["input_freeze_sha256"]
    assert independent["all_output_hashes_match"]
    assert independent["physical_inputs_unchanged"]
    for name in ("ac_cell_results.csv", "ac_witnesses.npz"):
        assert sha(EXP39 / name) == summary["output_sha256"][name]
    assert sha(EXP39 / "frozen_electrical_inputs.npz") == freeze["input_hashes"][
        "frozen_electrical_inputs.npz"]

    old = single_row(EXP33 / "strict_closed_contract_results.csv", CELL)
    capacity = single_row(EXP37 / "strict_closed_contract_results.csv",
                          CELL + "_capacity_25pct")
    original = np.load(EXP33 / "trajectories" / f"{CELL}_realized.npz")
    offered = np.load(EXP37 / "trajectories" / f"{CELL}_capacity_25pct_realized.npz")
    same_profiles = {name: bool(np.array_equal(original[name], offered[name]))
                     for name in ("true_reference_mw", "returned_meter_mw", "event_mask")}
    assert all(same_profiles.values())
    event_mask = original["event_mask"].astype(bool)
    nt = len(event_mask)
    assert nt == 108 and int(event_mask.sum()) == 8
    resource = float(old.realized_operator_cost_usd)
    assert resource == float(capacity.realized_operator_cost_usd)
    payments = {
        "fixed_10pct_request": float(old.capped_realized_payment_usd),
        "capacity_25pct_offer": float(capacity.capped_realized_payment_usd),
    }
    old_saving = float(old.realized_n1_full_horizon_saving_usd)
    assert old_saving == float(capacity.realized_n1_full_horizon_saving_usd)

    all_cells = pd.read_csv(EXP39 / "ac_cell_results.csv")
    selected = all_cells[(all_cells.day == 114) & (all_cells.regime == "nominal") &
                         (all_cells.method == "joint_spatial_risk")]
    keys = ["role", "slot", "outage", "ac_case_sha256"]
    joint = selected[selected.estimator == "joint"].sort_values(keys).reset_index(drop=True)
    core = selected[selected.estimator == "core"].sort_values(keys).reset_index(drop=True)
    assert joint[keys].equals(core[keys])
    outages = list(map(int, freeze["connected_outages"]))
    assert sorted(joint.outage.unique()) == sorted(outages)
    assert len(joint) == 2 * nt * len(outages)
    assert joint.outcome.eq("certified").all()
    assert joint.certificate_success.eq(1).all()
    assert not joint.duplicated(["role", "slot", "outage"]).any()

    inputs = np.load(EXP39 / "frozen_electrical_inputs.npz")
    witnesses = np.load(EXP39 / "ac_witnesses.npz")
    cached = {}
    max_increment_error = 0.0
    max_nonreference_deviation = 0.0
    max_dispatch_balance_error = 0.0
    max_loss_balance_error = 0.0
    for row in joint.itertuples():
        digest = row.ac_case_sha256
        if digest in cached:
            continue
        gen = inputs[digest + "_gen"]
        costs = inputs[digest + "_gencost"]
        bus = inputs[digest + "_bus"]
        branch = inputs[digest + "_branch"]
        dc_pg = inputs[digest + "_shared_pg"]
        ac_pg = witnesses[digest + "_gen"][:, 1]
        ac_branch = witnesses[digest + "_branch"]
        ref = int(row.reference_generator_index)
        others = np.arange(len(dc_pg)) != ref
        assert np.all(gen[:, 7] > 0)
        assert np.all(costs[:, 3] == 3)
        assert np.all(np.isfinite(ac_pg))
        deviation = float(np.max(np.abs(ac_pg[others] - dc_pg[others])))
        max_nonreference_deviation = max(max_nonreference_deviation, deviation)
        assert deviation < 1e-6
        dc_balance = abs(float(dc_pg.sum() - bus[:, 2].sum()))
        max_dispatch_balance_error = max(max_dispatch_balance_error, dc_balance)
        assert dc_balance < 1e-6
        loss_mw = float(ac_pg.sum() - dc_pg.sum())
        branch_loss_mw = float(np.sum(ac_branch[:, 13] + ac_branch[:, 15]))
        loss_error = abs(loss_mw - branch_loss_mw)
        max_loss_balance_error = max(max_loss_balance_error, loss_error)
        assert loss_error < 1e-5
        delta = float(ac_pg[ref] - dc_pg[ref])
        a, b, _ = costs[ref, 4:7]
        analytical_increment = float(a * (2 * dc_pg[ref] * delta + delta**2) + b * delta)
        native_dc = native_cost(dc_pg, costs)
        native_ac = native_cost(ac_pg, costs)
        error = abs(native_ac - native_dc - analytical_increment)
        max_increment_error = max(max_increment_error, error)
        assert error < 1e-8
        cached[digest] = dict(
            native_dc_usd_per_hour=native_dc,
            native_ac_usd_per_hour=native_ac,
            pwl_dc_usd_per_hour=pwl_cost(dc_pg, gen, costs),
            pwl_ac_usd_per_hour=pwl_cost(ac_pg, gen, costs),
            loss_mw=loss_mw,
            reference_generator_index=ref,
            branch=branch,
        )

    results = []
    for outage in sorted(outages):
        block = joint[joint.outage == outage]
        roles = {}
        per_slot = {}
        for role in ("no_event", "event"):
            rows = block[block.role == role].sort_values("slot")
            assert rows.slot.tolist() == list(range(nt))
            assert rows.interval.eq(np.where(event_mask, "event", "recovery")).all()
            values = {name: np.array([cached[h][name] for h in rows.ac_case_sha256])
                      for name in ("native_dc_usd_per_hour", "native_ac_usd_per_hour",
                                   "pwl_dc_usd_per_hour", "pwl_ac_usd_per_hour", "loss_mw")}
            per_slot[role] = values
            roles[role] = {name.replace("usd_per_hour", "usd").replace("loss_mw", "loss_mwh"):
                           float(DT_HOURS * values[name].sum()) for name in values}
        digest = block.iloc[0].ac_case_sha256
        branch = cached[digest]["branch"]
        endpoints = None if outage < 0 else branch[outage, :2].astype(int).tolist()
        entry = dict(outage=outage, branch_buses=endpoints,
                     topology="intact" if outage < 0 else f"line_{endpoints[0]}_{endpoints[1]}_out",
                     slots_per_role=nt, roles=roles)
        savings = {}
        for name in ("native_dc_usd_per_hour", "native_ac_usd_per_hour",
                     "pwl_dc_usd_per_hour", "pwl_ac_usd_per_hour"):
            delta = DT_HOURS * (per_slot["no_event"][name] - per_slot["event"][name])
            key = name.replace("_usd_per_hour", "")
            full = float(delta.sum())
            savings[key] = dict(
                full_horizon_saving_usd=full,
                event_only_saving_usd=float(delta[event_mask].sum()),
                recovery_cost_usd=float(-delta[~event_mask].sum()),
                saving_after_resource_cost_usd=full - resource,
                net_after_resource_and_payment_usd={offer: full - resource - payment
                                                    for offer, payment in payments.items()},
            )
        assert abs(savings["pwl_dc"]["full_horizon_saving_usd"] - old_saving) < 1e-8
        entry["cost_evaluations"] = savings
        entry["native_loss_balancing_effect_on_saving_usd"] = (
            savings["native_ac"]["full_horizon_saving_usd"] -
            savings["native_dc"]["full_horizon_saving_usd"])
        entry["pwl_loss_balancing_effect_on_saving_usd"] = (
            savings["pwl_ac"]["full_horizon_saving_usd"] -
            savings["pwl_dc"]["full_horizon_saving_usd"])
        results.append(entry)

    native_dc_saving = results[0]["cost_evaluations"]["native_dc"]["full_horizon_saving_usd"]
    for path in source_paths:
        assert sha(path) == inputs_before[str(path.relative_to(ROOT))]
    report = dict(
        scope="retrospective feasible-dispatch cost evaluation; no optimization, no new decisions",
        finalized_at_utc=datetime.now(timezone.utc).isoformat(),
        parent_id=f"joint/{CELL}",
        identical_core_parent_confirmed=True,
        capacity_offer_same_physical_trajectories=same_profiles,
        full_horizon_slots=nt, interval_hours=DT_HOURS,
        fixed_topologies=outages, electrical_rows_evaluated=len(joint),
        unique_electrical_cases_evaluated=len(cached),
        all_selected_rows_certified=True,
        topology_policy="Each topology is held fixed for all 108 baseline and event slots; no per-slot selection.",
        dispatch_policy="Saved nonreference active outputs fixed; original reference unit supplies saved AC loss recourse.",
        native_cost="Sum_i (a_i P_i^2 + b_i P_i + c_i) USD/hour from each frozen gencost; unchanged commitment, no startup/shutdown charges.",
        original_ledger_cost="Ten equal-width chord segments per generator, exactly matching solve_n1_sced; original lossless DC ledger reproduced.",
        estimator_scope="Cost evaluates feasible points; differences are neither AC optimal savings nor a certified lower bound on AC optimal savings.",
        resource_cost_usd=resource, payments_usd=payments,
        original_dc_pwl_saving_usd=old_saving,
        same_dc_dispatch_native_saving_usd=native_dc_saving,
        pwl_minus_native_dc_saving_usd=old_saving - native_dc_saving,
        results_by_fixed_topology=results,
        verification=dict(
            original_frozen_input_and_output_hashes_match=True,
            all_input_bytes_unchanged_after_calculation=True,
            maximum_nonreference_pg_deviation_mw=max_nonreference_deviation,
            maximum_lossless_dispatch_balance_error_mw=max_dispatch_balance_error,
            maximum_loss_vs_branch_balance_error_mw=max_loss_balance_error,
            maximum_native_slack_analytical_cost_error_usd_per_hour=max_increment_error,
        ),
        source_sha256=inputs_before,
        diagnostic_source_sha256=sha(Path(__file__)),
    )
    (HERE / "nov29_ac_cost_sensitivity.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    write_markdown(report)
    print(json.dumps({"scope": report["scope"], "rows": len(joint),
                      "original_dc_saving": old_saving,
                      "same_dc_native_saving": native_dc_saving,
                      "native_ac_saving_by_topology": {
                          x["topology"]: x["cost_evaluations"]["native_ac"]["full_horizon_saving_usd"]
                          for x in results}}, indent=2))


def write_markdown(report: dict) -> None:
    rows = report["results_by_fixed_topology"]
    text = [
        "# 完整 AC 可行调度的经济敏感性核查", "",
        "## 核查范围与主要结论", "",
        "本诊断复用 Exp39 已验证的 day 114 名义网络联合空间方案，覆盖基准臂与响应臂各 108 个 15 分钟时段。"
        "完整网络和 6 个连通单线故障分别贯穿整个周期。两个合同付款方案对应的基准、响应及事件掩码逐位一致；"
        "core 与 joint 的电气输入哈希也一致。原实验文件、决策与证书均保持原样。", "",
        f"原 DC 账本的十段线性化成本节约为 {report['original_dc_pwl_saving_usd']:.9f} USD。"
        f"在同一 DC 有功出力上直接代入原生二次成本函数，节约为 {report['same_dc_dispatch_native_saving_usd']:.9f} USD，"
        f"相差 {report['pwl_minus_native_dc_saving_usd']:.9f} USD。"
        "该差额超过原容量报价合同 0.368742 USD 的经济余量。"
        "原生二次成本评价保存的 AC 可行轨迹后，容量报价的 7 个固定拓扑净值均为负。"
        "沿用原十段线性化成本时，固定 6–7 线路故障的全周期净值也转负。", "",
        "## 计算口径", "",
        "每个发电机的原生运行成本取冻结 MATPOWER `gencost` 的二次多项式：", "",
        r"\[ C^{\mathrm{quad}}(P_t)=\sum_i(a_iP_{it}^2+b_iP_{it}+c_i),\qquad"
        r"\Delta V_k=0.25\sum_{t=0}^{107}\left[C(P^{0,k}_t)-C(P^{1,k}_t)\right]. \]", "",
        "启停成本列不按时段重复计费，所有机组承诺状态保持原样。"
        "参考机组之外的有功出力固定于原 DC 计划；参考机组有功采用已保存、满足约束的损耗平衡值。"
        "另一成本口径使用原调度器在每台机组功率上下界间的 10 个等宽弦段，已重现原 DC 账本至 1e−8 USD。", "",
        r"\[ N_{k,q}=\Delta V_k-9.8-\pi_q,\quad"
        r"\pi_{\mathrm{fixed}}=4.614830155642289,\quad"
        r"\pi_{\mathrm{capacity}}=9.779029515043940\quad\mathrm{USD}. \]", "",
        "每行采用一个固定故障拓扑下的完整周期，保留该拓扑所有时段。"
        "这些数值是已证可行调度之间的成本差，AC 最优收益及其下界需独立的最优化与界证明。", "",
        "## 原生二次成本评价", "",
        "| 固定拓扑 | 完整周期节约 (USD) | 扣资源成本 (USD) | 固定请求净值 (USD) | 容量报价净值 (USD) |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        cost = row["cost_evaluations"]["native_ac"]
        label = "完整网络" if row["outage"] < 0 else "断线 " + "–".join(map(str, row["branch_buses"]))
        text.append(f"| {label} | {cost['full_horizon_saving_usd']:.6f} | "
                    f"{cost['saving_after_resource_cost_usd']:.6f} | "
                    f"{cost['net_after_resource_and_payment_usd']['fixed_10pct_request']:.6f} | "
                    f"{cost['net_after_resource_and_payment_usd']['capacity_25pct_offer']:.6f} |")
    text += ["", "## 保留原十段线性化成本的对照", "",
             "| 固定拓扑 | 完整周期节约 (USD) | 损耗平衡引起的节约变化 (USD) | 固定请求净值 (USD) | 容量报价净值 (USD) |",
             "|---|---:|---:|---:|---:|"]
    for row in rows:
        cost = row["cost_evaluations"]["pwl_ac"]
        label = "完整网络" if row["outage"] < 0 else "断线 " + "–".join(map(str, row["branch_buses"]))
        text.append(f"| {label} | {cost['full_horizon_saving_usd']:.6f} | "
                    f"{row['pwl_loss_balancing_effect_on_saving_usd']:.6f} | "
                    f"{cost['net_after_resource_and_payment_usd']['fixed_10pct_request']:.6f} | "
                    f"{cost['net_after_resource_and_payment_usd']['capacity_25pct_offer']:.6f} |")
    check = report["verification"]
    text += ["", "## 验证与复现", "",
             f"共核算 {report['electrical_rows_evaluated']} 条已证电气状态，"
             f"对应 {report['unique_electrical_cases_evaluated']} 个唯一输入。"
             f"非参考机组有功偏差最大 {check['maximum_nonreference_pg_deviation_mw']:.3e} MW；"
             f"总发电增量与支路损耗之差最大 {check['maximum_loss_vs_branch_balance_error_mw']:.3e} MW。"
             "参考机组成本增量还通过二次函数解析展开逐状态复算：", "",
             r"\[ C_r(P_r+\ell)-C_r(P_r)=a_r(2P_r\ell+\ell^2)+b_r\ell. \]", "",
             f"该交叉核查最大误差 {check['maximum_native_slack_analytical_cost_error_usd_per_hour']:.3e} USD/hour。"
             "JSON 保存全部固定拓扑的分臂成本、事件节约、恢复成本、损耗电量、输入和诊断脚本的 SHA-256。"
             "本诊断为事后敏感性分析，未重解 AC 最优潮流，也未改变原始实验的准入标记。", "",
             "```bash", "python reports/reproducibility/nov29_ac_cost_sensitivity.py", "```", "",
             "## 对当前经济结论的影响", "",
             "容量报价的原 DC 经济余量对成本离散化和全周期损耗均敏感。"
             "论文中的正收益结论应同时给出成本模型与物理口径；"
             "全合同经济准入的后续版本需用原生成本及与执行一致的网络成本核验。"
             "若继续优化收益，应在冻结的候选规则下联合修改调度与报价，并对所有同域比较方法重算。", ""]
    (HERE / "nov29_ac_cost_sensitivity.md").write_text("\n".join(text))


if __name__ == "__main__":
    main()
