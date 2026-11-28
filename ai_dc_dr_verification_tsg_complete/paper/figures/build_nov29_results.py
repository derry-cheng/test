"""Render manuscript results from the final November 29 experiment ledgers."""
from pathlib import Path
import hashlib
import json
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import build_revision_results as previous

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "paper/figures"
TABLE = ROOT / "paper/tables"
E34 = ROOT / "experiments/exp34_independent_verification/results/state_v4"
E38 = ROOT / "experiments/exp38_conditional_queue/results"
E37 = ROOT / "experiments/exp37_capacity_quotation/results"
E39 = ROOT / "experiments/exp39_full_horizon_ac/results"
E40 = ROOT / "experiments/exp40_exact_value_contract"
NUMERIC_TABLES = []
EXECUTION_CONTROLS = []
NETWORK_DOMAINS = []
COLS = ["nrmse", "mean_false_credit_mwh", "tail90_false_credit_mwh", "mean_under_credit_mwh", "f1"]
SCALE = np.array([1., 1000., 1000., 1000., 1.])


def record(path):
    return dict(path=str(path.relative_to(ROOT)), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def selected(path, method):
    frame = pd.read_csv(path)
    row = frame[(frame.method == method) & (frame.split == "evaluation_retrospective")]
    assert len(row) == 1
    return row.iloc[0][COLS].to_numpy(dtype=float) * SCALE


def verification():
    old = E34 / "summary_metrics.csv"
    gate = E38 / "summary_metrics.csv"
    settlement = E38 / "settlement_conditioned/summary_metrics.csv"
    groups = [
        ("A. Gate-time reference", [
            ("History with gate state", old, "HistoricalState"),
            ("Declaration ridge with state", old, "DeclarationRidgeState"),
            ("Extra trees with state", old, "ExtraTreesState"),
            ("Physical boosting with state", old, "PhysicalHGBState"),
            ("Conditional workload curve", old, "ConditionalWorkCurve"),
            ("Meter persistence", old, "MeterPersistence"),
            ("Unconstrained pooled forecast", old, "SingleProjection"),
            ("Mean-only reference pool", old, "TotalOnly_0.75"),
            ("Joint reference pool", old, "Joint_0.75"),
            ("Empirical queue, 14-day history", gate, "EmpiricalQueue14"),
            ("Forecast-residual queue, 14-day history", gate, "ResidualQueue14"),
            ("Conditional queue, selected 28-day history", gate, "ConditionalQueue28"),
            ("Conditional queue + mean risk", gate, "QueueCommonMean"),
            (r"\textbf{Conditional queue + joint risk}", gate, "QueueCommonJoint"),
        ]),
        ("B. Common-meter settlement", [
            ("Empirical queue", settlement, "EmpiricalQueue14"),
            ("Forecast-residual queue", settlement, "ResidualQueue14"),
            ("Conditional queue, selected 14-day history", settlement, "ConditionalQueue14"),
            ("Conditional queue + mean risk", settlement, "SettlementMean"),
            (r"\textbf{Conditional queue + joint risk}", settlement, "SettlementJoint"),
        ]),
    ]
    lines = [r"\begin{table*}[!t]", r"\centering",
        r"\caption{Verification on the same 65 days and uncapped credit target. The gate-time and common-meter information policies are distinct; every comparator within a policy receives identical observations. Excess, tail, and omitted credit are kWh/day; the tail uses the worst seven days. Bold values are best within each information policy.}",
        r"\label{tab:verification}", r"\footnotesize", r"\setlength{\tabcolsep}{8pt}",
        r"\begin{tabular}{@{}lrrrrr@{}}", r"\toprule",
        r"Method & nRMSE & Excess credit & Tail excess & Under-credit & Pooled $F_1$\\"]
    schema = []
    for title, rows in groups:
        lines += [r"\midrule", r"\multicolumn{6}{@{}l}{\textit{" + title + r"}}\\"]
        values = np.array([selected(path, method) for label, path, method in rows])
        best = np.r_[values[:, :4].min(axis=0), values[:, 4].max()]
        for (label, path, method), row in zip(rows, values):
            cells = []
            for value, optimum in zip(row, best):
                text = f"{value:.3f}"
                if np.isclose(value, optimum, atol=1e-10, rtol=1e-7):
                    text = r"\textbf{" + text + "}"
                cells.append(text)
            lines.append(label + " & " + " & ".join(cells) + r"\\")
            schema.append(dict(label=label, csv=str(path.relative_to(ROOT)), method=method,
                split="evaluation_retrospective", columns=COLS, factors=SCALE.tolist(), decimals=3))
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table*}"]
    (TABLE / "verification.tex").write_text("\n".join(lines) + "\n")

    data = pd.read_csv(settlement).query("split == 'evaluation_retrospective'").set_index("method")
    ci = pd.read_csv(E38 / "settlement_conditioned/SettlementJoint_paired_intervals.csv")
    ci = ci[(ci.comparator == "SettlementMean") & (ci.bootstrap_scheme == "moving_block_7_primary")].set_index("metric")
    fig, axes = plt.subplots(1, 2, figsize=(7.05, 2.15), gridspec_kw={"width_ratios": [1.02, 1.]})
    ax = axes[0]
    points = [("EmpiricalQueue14", "Empirical", "#657482", "o", (6, -10)),
              ("ResidualQueue14", "Residual", "#305C88", "D", (6, 3)),
              ("ConditionalQueue14", "Conditional", "#78618B", "^", (-53, 5)),
              ("SettlementJoint", "Joint risk", "#227969", "s", (-10, -16))]
    for name, label, color, marker, offset in points:
        row = data.loc[name]
        x, y = row.mean_false_credit_mwh * 1000, row.f1
        ax.scatter(x, y, color=color, marker=marker, s=28, zorder=3)
        ax.annotate(label, (x, y), xytext=offset, textcoords="offset points", fontsize=8, color=color)
    ax.set(xlim=(.445, .625), ylim=(.54, .65), xlabel="Mean excess credit (kWh/day)", ylabel="Pooled credit $F_1$")
    ax.set_title("(a) Common-meter credit estimates", loc="left", fontsize=9)
    ax.grid(alpha=.18, lw=.5)
    ax = axes[1]
    metrics = [("false_credit_mwh", "Mean excess"), ("tail90_false_credit_mwh", "Tail excess"),
               ("under_credit_mwh", "Under-credit")]
    for y, (key, label) in enumerate(metrics):
        row = ci.loc[key]
        point, low, high = np.array([row.difference, row.ci95_low, row.ci95_high]) * 1000
        ax.errorbar(point, y, xerr=[[point-low], [high-point]], fmt="o", color="#227969",
                    capsize=3, ms=4, lw=1.1)
    ax.axvline(0, color="#657482", ls="--", lw=.8)
    ax.set_yticks(range(3), [label for _, label in metrics])
    ax.set(ylim=(2.5, -.5), xlim=(-.065, .027), xlabel="Joint minus mean-only (kWh/day)")
    ax.set_title("(b) Paired 95% block intervals", loc="left", fontsize=9)
    ax.grid(axis="x", alpha=.18, lw=.5)
    fig.tight_layout(w_pad=1.6, pad=.35)
    previous.save(fig, "fig_verification_frontier")
    return schema


def execution():
    control_path = ROOT / "experiments/exp33_spatial_contract/results/all_contract_cells.csv"
    primary = pd.read_csv(control_path).query("evidence_suite == 'closing_joint'")
    methods = [("temporal_risk", "Fixed-site risk"), ("spatial_cost", "Spatial cost"),
               ("mean_risk_only", "Mean-only risk"), ("tail_risk_only", "Tail-only risk"),
               ("joint_spatial_risk", r"\textbf{Joint spatial risk}")]
    lines = [r"\begin{table}[!t]", r"\centering",
        r"\caption{Physical/risk controls over six cases per method, and native-cost quotations for the 14-day conditional reference on nominal day 114. Net value is the minimum realized AC-policy margin across all seven fixed topologies. All six quantity rules are retained.}",
        r"\label{tab:execution}", r"\footnotesize", r"\setlength{\tabcolsep}{3pt}",
        r"\begin{tabular}{@{}lrrrr@{}}", r"\toprule",
        r"Method & Execution & Risk & \multicolumn{2}{r}{Max. s}\\", r"\midrule"]
    for method, label in methods:
        rows = primary[primary.method == method]
        n, ok, risk = len(rows), int(rows.success.eq(True).sum()), int(rows.planned_risk_pass.eq(True).sum())
        lines.append(f"{label} & {ok}/{n} & {risk}/{n} & " +
                     r"\multicolumn{2}{r}{" + f"{rows.elapsed_seconds.max():.2f}" + r"}\\")
        EXECUTION_CONTROLS.append(dict(label=label, csv=str(control_path.relative_to(ROOT)),
            filters=dict(evidence_suite="closing_joint", method=method), denominator=n))
    source = E40 / "final_results/all_contract_results.csv"
    all_offers = pd.read_csv(source)
    rows = all_offers[(all_offers.suite == "closing_queue14") &
                     (all_offers.method == "joint_spatial_risk")].set_index("offer")
    lines += [r"\midrule", r"\multicolumn{5}{@{}l}{\textit{Native-cost offered quantities and admission}}\\",
              r"Rule & MWh & Paid USD & Net USD & Admitted\\"]
    quote_rows = []
    labels = [("fixed_10pct_reference", "Fixed request"),
              ("economic_capacity_25pct", r"Capacity 25\%"),
              ("economic_capacity_50pct", r"\textbf{Capacity 50\%}"),
              ("economic_capacity_75pct", r"Capacity 75\%"),
              ("economic_capacity_100pct", r"Capacity 100\%"),
              ("planning_ac_quantity", "AC-valued maximum")]
    columns = ["service_commitment_mwh", "realized_payment_usd",
               "realized_ac_minimum_margin_usd", "strict_native_ac_admitted"]
    for offer, label in labels:
        row = rows.loc[offer]
        status = "Yes" if row.strict_native_ac_admitted else "No"
        lines.append(f"{label} & {row.service_commitment_mwh:.3f} & {row.realized_payment_usd:.3f} & "
                     f"{row.realized_ac_minimum_margin_usd:.3f} & {status}" + r"\\")
        quote_rows.append(dict(label=label, csv=str(source.relative_to(ROOT)),
            filters=dict(suite="closing_queue14", method="joint_spatial_risk", offer=offer),
            columns=columns, factors=[1, 1, 1, 1], decimals=3,
            value_maps={"strict_native_ac_admitted": {"true": "Yes", "false": "No"}}))
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    (TABLE / "execution.tex").write_text("\n".join(lines) + "\n")
    NUMERIC_TABLES.append(dict(path="paper/tables/execution.tex", rows=quote_rows))

    ledger = pd.read_csv(E40 / "ac_native/all_offers/paper_queue14_fixed_and_half.csv")
    sample = ledger[ledger.offer == "economic_capacity_50pct"].iloc[0]
    series = pd.read_csv(E40 / "ac_native/all_offers/paper_queue14_worst_topology_slots.csv")
    fig, axes = plt.subplots(2, 1, figsize=(3.42, 3.35), gridspec_kw={"height_ratios": [1.08, 1]})
    ax = axes[0]
    xx = series.hours_after_gate.to_numpy()
    ref, meter = series.baseline_task_load_mw.to_numpy(), series.event_task_load_mw.to_numpy()
    ax.step(xx, ref, where="post", color=previous.C["gray"], lw=1, label="No-event reference")
    ax.step(xx, meter, where="post", color=previous.C["teal"], lw=1.05, label="Executed response")
    ax.axvspan(0, 2, color="#E4EEF6", alpha=.65, zorder=-1)
    ax.text(.6, max(ref) * .90, "Event", fontsize=8, color=previous.C["blue"])
    ax.set(xlabel="Hours after commitment", ylabel="Benchmark GPU load (MW)",
           xlim=(0, xx[-1]), ylim=(0, max(ref.max(), meter.max()) * 1.08))
    ax.set_title("(a) Complete task execution", loc="left", fontsize=9)
    ax.legend(frameon=False, fontsize=7.4, loc="upper right", handlelength=1.7)
    ax.grid(axis="y", color="#E2E7EC", lw=.5)
    vals = [sample.native_ac_event_saving_usd, sample.native_ac_full_saving_usd,
            sample.native_ac_full_saving_usd - sample.resource_cost_usd,
            sample.native_ac_minimum_margin_usd]
    ax = axes[1]
    bars = ax.bar(range(4), vals, color=["#93A9BD", previous.C["blue"], "#68A69A", previous.C["teal"]], width=.62)
    ax.bar_label(bars, labels=[f"{v:.2f}" for v in vals], padding=2, fontsize=7.5)
    ax.set_xticks(range(4), ["Event-only\nsaving", "Full-cycle\nsaving", "After resource\ncost", "After contracted\npayment"], fontsize=7.3)
    ax.set(ylabel="Native AC-policy value (USD)", ylim=(0, max(vals) * 1.18))
    ax.set_title("(b) Complete-cycle native cost", loc="left", fontsize=9)
    ax.grid(axis="y", color="#E2E7EC", lw=.5)
    ax.set_axisbelow(True)
    for ax in axes:
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
    fig.tight_layout(h_pad=.9)
    previous.save(fig, "fig_contract_execution")


def network():
    old_plan_path = ROOT / "experiments/exp36_current_ac/results/planned_reactive/summary.csv"
    old_real_path = E39 / "summary_by_domain.csv"
    new_plan_path = E40 / "ac_native/planned/results/summary_by_domain.csv"
    new_real_path = E40 / "ac_native/realized/results/summary_by_domain.csv"
    groups = [
        ("Original dispatch: planned peaks / full realized", old_plan_path, old_real_path,
         [("temporal_risk", "Fixed-site risk"), ("spatial_cost", "Spatial cost"),
          ("joint_spatial_risk", r"\textbf{Joint spatial risk}")]),
        ("Native-cost dispatch: both full horizon", new_plan_path, new_real_path,
         [("temporal_risk", "Native-cost fixed site"),
          ("joint_spatial_risk", r"\textbf{Native-cost spatial}")]),
    ]
    lines = [r"\begin{table}[!t]", r"\centering",
        r"\caption{AC certification with fixed preventive active power and bounded reactive recourse. Each dispatch policy uses its own new generation witnesses. Complete declared denominators include all estimators, roles, and connected outages.}",
        r"\label{tab:ac}", r"\footnotesize", r"\setlength{\tabcolsep}{3pt}",
        r"\begin{tabular}{@{}lrrr@{}}", r"\toprule",
        r"Method & Planning & Realized & Max. load\\"]
    for title, p_path, r_path, methods in groups:
        planned, realized = pd.read_csv(p_path), pd.read_csv(r_path)
        lines += [r"\midrule", r"\multicolumn{4}{@{}l}{\textit{" + title + r"}}\\"]
        for method, label in methods:
            p, r = planned[planned.method == method], realized[realized.method == method]
            p_load = p["max_loading"] if "max_loading" in p else p["max_apparent_loading"]
            max_load = max(p_load.max(), r.max_loading.max())
            lines.append(f"{label} & {int(p.certified.sum())}/{int(p.declared_cells.sum())} & "
                         f"{int(r.certified.sum())}/{int(r.declared_cells.sum())} & {max_load:.3f}" + r"\\")
            NETWORK_DOMAINS.append(dict(label=label, planned_csv=str(p_path.relative_to(ROOT)),
                realized_csv=str(r_path.relative_to(ROOT)), method=method, decimals=3))
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    (TABLE / "network.tex").write_text("\n".join(lines) + "\n")


def provenance(schema):
    original = ROOT / "experiments/exp33_spatial_contract/results"
    groups = [
        ([TABLE / "verification.tex"], [E34 / "summary_metrics.csv", E38 / "summary_metrics.csv",
            E38 / "settlement_conditioned/summary_metrics.csv"], "Fourteen gate-time rows and five common-meter rows; 65 identical evaluation days", "native kWh; dimensionless nRMSE and pooled F1"),
        ([FIG / "fig_verification_frontier.pdf", FIG / "fig_verification_frontier.png"],
            [E38 / "settlement_conditioned/summary_metrics.csv", E38 / "settlement_conditioned/SettlementJoint_paired_intervals.csv"],
            "Common-meter information domain; primary seven-day block intervals, 2000 replicates", "native kWh/day and pooled credit F1"),
        ([TABLE / "execution.tex"], [original / "all_contract_cells.csv", E40 / "final_results/all_contract_results.csv"],
            "Original six-case physical/risk controls; all six predeclared conditional14 spatial native-cost quotation rules", "counts, seconds, benchmark MWh and USD"),
        ([FIG / "fig_contract_execution.pdf", FIG / "fig_contract_execution.png"],
            [E40 / "ac_native/all_offers/paper_queue14_fixed_and_half.csv", E40 / "ac_native/all_offers/paper_queue14_worst_topology_slots.csv"],
            "Frozen conditional14 spatial 50% economic-capacity offer; native-cost AC policy, its worst fixed topology over all 108 slots", "benchmark MW with K=10000 and USD"),
        ([TABLE / "network.tex"], [ROOT / "experiments/exp36_current_ac/results/planned_reactive/summary.csv",
            E39 / "summary_by_domain.csv", E40 / "ac_native/planned/results/summary_by_domain.csv", E40 / "ac_native/realized/results/summary_by_domain.csv"], "Original planned-peak/full-realized domain plus both full-horizon native-cost dispatch domains", "certified/declared cells and branch loading ratio"),
        ([TABLE / "integrity.tex"], [ROOT / "experiments/exp34_independent_verification/results/paired_v3/declaration_attack_audit.csv"],
            "All eight fixed-work declaration changes", "native kWh"),
    ]
    artifacts = []
    for paths, sources, selection, units in groups:
        for path in paths:
            artifacts.append(dict(**record(path), sources=[record(p) for p in sources] + [record(FIG / "build_revision_results.py")],
                                  selection=selection, units=units))
    data = dict(generator=record(Path(__file__).resolve()), artifacts=artifacts,
        data_table_source=record(ROOT / "experiments/exp34_independent_verification/results/online_v3/unit_and_source_audit.json"),
        framework_diagram_source=record(FIG / "build_contract_diagrams.mjs"), verification_rows=schema,
        numeric_tables=NUMERIC_TABLES, execution_controls=EXECUTION_CONTROLS, network_domains=NETWORK_DOMAINS)
    (FIG / "revision_artifact_sources.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    schema = verification()
    execution()
    network()
    previous.integrity()
    provenance(schema)
