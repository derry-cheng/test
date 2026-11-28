"""Generate publication tables and figures directly from frozen result CSVs."""
from pathlib import Path
import json
import os
import subprocess
os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "paper/figures"
TABLE = ROOT / "paper/tables"
TABLE.mkdir(exist_ok=True)
plt.rcParams.update({
    "font.family":"serif", "font.serif":["Nimbus Roman", "Times New Roman", "DejaVu Serif"],
    "font.size":9, "axes.labelsize":9, "axes.titlesize":9, "xtick.labelsize":8,
    "ytick.labelsize":8, "legend.fontsize":8, "axes.linewidth":.6,
    "mathtext.fontset":"stix", "pdf.fonttype":42, "ps.fonttype":42, "savefig.dpi":300,
})
C = {"blue":"#305C88", "teal":"#227969", "gold":"#976B21", "purple":"#78618B", "gray":"#657482"}


def save(fig, name):
    # PGF delegates text to the same embedded Type 1 Times-compatible fonts
    # as the manuscript.  Matplotlib's Type 42 path mislabels these CFF OTF
    # system fonts as TrueType and produces reader-dependent PDF rendering.
    pdf = FIG / (name + ".pdf")
    with plt.rc_context({
        "pgf.texsystem": "pdflatex",
        "pgf.rcfonts": False,
        "pgf.preamble": r"\usepackage{times}\pdfmapfile{=ps2pk35.map}",
    }):
        fig.savefig(pdf, backend="pgf", bbox_inches="tight", pad_inches=.03)
    subprocess.run(["pdftoppm", "-f", "1", "-singlefile", "-r", "300",
                    "-png", str(pdf), str(FIG / name)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    plt.close(fig)


def verification():
    source = ROOT / "experiments/exp34_independent_verification/results/state_v4"
    all_metrics = pd.read_csv(source/"summary_metrics.csv")
    metrics = all_metrics[all_metrics.split.eq("evaluation_retrospective")].set_index("method")
    labels = {
        "HistoricalState":"History with gate state",
        "DeclarationRidgeState":"Declaration ridge with state",
        "ExtraTreesState":"Extra trees with state",
        "PhysicalHGBState":"Physical boosting with state",
        "ConditionalWorkCurve":"Conditional workload curve",
        "MeterPersistence":"Meter persistence",
        "SingleProjection":"Unconstrained pooled forecast",
        "TotalOnly_0.75":"Mean-only risk pool",
        "Joint_0.75":r"\textbf{Joint-risk pool (proposed)}",
    }
    cols=["nrmse","mean_false_credit_mwh","tail90_false_credit_mwh","mean_under_credit_mwh","f1"]
    chosen=metrics.loc[list(labels),cols].copy()
    chosen.iloc[:,1:4] *= 1000
    best=[chosen[c].min() if c!="f1" else chosen[c].max() for c in cols]
    lines=[r"\begin{table*}[!t]",r"\centering",
           r"\caption{Matched gate-state verification on 65 evaluation days. Credit columns are kWh/day; the tail averages the worst seven days. $F_1$ pools credited-energy overlap across days. Bold numbers are column bests.}",
           r"\label{tab:verification}",r"\footnotesize",r"\setlength{\tabcolsep}{8pt}",
           r"\begin{tabular}{@{}lrrrrr@{}}",r"\toprule",
           r"Method & nRMSE & False credit & Tail false credit & Under-credit & Pooled $F_1$\\",r"\midrule"]
    for key,label in labels.items():
        values=[]
        for i,v in enumerate(chosen.loc[key]):
            value=f"{v:.3f}"
            if np.isclose(v,best[i],rtol=1e-7,atol=1e-10): value=r"\textbf{"+value+"}"
            values.append(value)
        lines.append(label+" & "+" & ".join(values)+r"\\")
    lines += [r"\bottomrule",r"\end{tabular}",r"\end{table*}"]
    (TABLE/"verification.tex").write_text("\n".join(lines)+"\n")

    fig,axs=plt.subplots(1,2,figsize=(7.05,2.65),gridspec_kw={"width_ratios":[1.02,1]})
    ax=axs[0]
    for prefix,label,color,marker in [("TotalOnly","Mean-only risk",C["blue"],"o"),("Joint","Joint risk",C["teal"],"s")]:
        rows=metrics.loc[[f"{prefix}_{r}" for r in (.5,.75,1.)]]
        xx=rows.mean_false_credit_mwh.to_numpy()*1000; yy=rows.f1.to_numpy()
        ax.plot(xx,yy,color=color,marker=marker,lw=1.05,ms=4,label=label)
        for index,(x,y,r) in enumerate(zip(xx,yy,(.5,.75,1.))):
            if prefix=="Joint" and r==1.: continue
            offset=(5,-12) if prefix=="Joint" else (5,4)
            ax.annotate(f"{r:g}",(x,y),xytext=offset,textcoords="offset points",fontsize=7.5,color=color)
    for key,label,color,marker in [("ConditionalWorkCurve","Workload curve",C["purple"],"D"),("MeterPersistence","Meter persistence",C["gray"],"^")]:
        row=metrics.loc[key]
        ax.scatter(row.mean_false_credit_mwh*1000,row.f1,s=24,color=color,marker=marker,label=label,zorder=4)
    ax.set(xlabel="Mean false credit (kWh/day)",ylabel=r"Pooled credit $F_1$",ylim=(.20,.55),xlim=(.36,1.55))
    ax.set_title("(a) Risk budgets and credit overlap",loc="left",fontweight="bold")
    ax.grid(axis="y",color="#E2E7EC",lw=.5)
    ax.legend(loc="lower right",frameon=False,ncol=1,handlelength=1.4,borderpad=.2)
    for sp in ("top","right"): ax.spines[sp].set_visible(False)

    ci=pd.read_csv(source/"paired_confidence_intervals.csv")
    ci=ci[ci.method.eq("Joint_0.75") & ci.comparator.eq("TotalOnly_0.75") & ci.block_length.eq(7)]
    ax=axs[1]
    metric_labels=[("false_credit_mwh","Mean false credit"),("tail90_false_credit_mwh","Tail false credit"),("under_credit_mwh","Under-credit")]
    for y,(key,label) in enumerate(metric_labels[::-1]):
        row=ci[ci.metric.eq(key)].iloc[0]
        lo,hi,point=np.array([row.ci95_low,row.ci95_high,row.difference])*1000
        ax.hlines(y,lo,hi,color=C["teal"],lw=1.5)
        ax.vlines([lo,hi],y-.065,y+.065,color=C["teal"],lw=.8)
        ax.scatter(point,y,s=24,color=C["teal"],zorder=3)
    ax.axvline(0,color=C["gray"],ls="--",lw=.8)
    ax.set_yticks(range(3),[x[1] for x in metric_labels[::-1]])
    ax.set(xlabel="Joint risk minus mean-only risk (kWh/day)",ylim=(-.45,2.5))
    ax.set_title("(b) Paired 95% block intervals",loc="left",fontweight="bold")
    ax.grid(axis="x",color="#E2E7EC",lw=.5)
    for sp in ("top","right","left"): ax.spines[sp].set_visible(False)
    fig.tight_layout(w_pad=1.2)
    save(fig,"fig_verification_frontier")



def execution():
    folder = ROOT/"experiments/exp33_spatial_contract/results"
    all_cells = pd.read_csv(folder/"all_contract_cells.csv")
    primary = all_cells[all_cells.evidence_suite.eq("closing_joint")]
    methods = {"temporal_risk":"Fixed-site risk", "spatial_cost":"Spatial cost",
               "mean_risk_only":"Mean-only risk", "tail_risk_only":"Tail-only risk",
               "joint_spatial_risk":r"\textbf{Joint spatial risk}"}
    lines=[r"\begin{table}[!t]",r"\centering",
      r"\caption{Unified state-conditioned contracts: six cases per method. Execution requires positive scenario service and physical feasibility; risk counts require both original risk budgets. Full admission includes accuracy, procurement, seconds-level execution, and net value.}",
      r"\label{tab:execution}",r"\footnotesize",r"\setlength{\tabcolsep}{3.4pt}",
      r"\begin{tabular}{@{}lrrrr@{}}",r"\toprule",
      r"Method & Execution & Risk & Full & Max. s\\",r"\midrule"]
    for key,label in methods.items():
        d=primary[primary.method.eq(key)]
        n=len(d); ok=int(d.success.eq(True).sum()); risk=int(d.planned_risk_pass.eq(True).sum())
        full=int(d.full_strict_realized_admitted.eq(True).sum())
        lines.append(f"{label} & {ok}/{n} & {risk}/{n} & {full}/{n} & {d.elapsed_seconds.max():.2f}"+r"\\")
    lines += [r"\bottomrule",r"\end{tabular}",r"\end{table}"]
    (TABLE/"execution.tex").write_text("\n".join(lines)+"\n")

    example=primary[primary.day.eq(114)&primary.regime.eq("nominal")&primary.method.eq("joint_spatial_risk")].iloc[0]
    z=np.load(folder/"closing_joint/trajectories"/(example.cell+"_realized.npz"))
    ref=z["true_reference_mw"].sum(axis=0); meter=z["returned_meter_mw"].sum(axis=0)
    xx=np.arange(len(ref))*.25
    fig,axes=plt.subplots(2,1,figsize=(3.42,3.5),gridspec_kw={"height_ratios":[1.08,1]})
    ax=axes[0]
    ax.step(xx,ref,where="post",color=C["gray"],lw=1.0,label="No-event reference")
    ax.step(xx,meter,where="post",color=C["teal"],lw=1.05,label="Executed response")
    ax.axvspan(0,2,color="#E4EEF6",alpha=.65,zorder=-1)
    ax.text(.6,max(ref)*.90,"Event",fontsize=8,color=C["blue"])
    ax.set(xlabel="Hours after commitment",ylabel="Benchmark GPU load (MW)",xlim=(0,xx[-1]),ylim=(0,max(ref.max(),meter.max())*1.08))
    ax.set_title("(a) Complete task execution",loc="left",fontweight="bold")
    ax.legend(frameon=False,fontsize=7.4,loc="upper right",handlelength=1.7)
    ax.grid(axis="y",color="#E2E7EC",lw=.5)
    vals=[example.realized_n1_event_only_saving_usd,
          example.realized_n1_full_horizon_saving_usd,
          example.capped_realized_social_surplus_usd,
          example.capped_realized_conservative_contract_margin_usd]
    labels=["Event-only\nsaving", "Full-cycle\nsaving", "After resource\ncost", "After contracted\npayment"]
    ax=axes[1]
    bars=ax.bar(range(4),vals,color=["#93A9BD",C["blue"],"#68A69A",C["teal"]],width=.62)
    ax.bar_label(bars,labels=[f"{v:.2f}" for v in vals],padding=2,fontsize=7.5)
    ax.set_xticks(range(4),labels,fontsize=7.3)
    ax.set(ylabel="Value (USD)",ylim=(0,max(vals)*1.18))
    ax.set_title("(b) Full-cycle contract value",loc="left",fontweight="bold")
    ax.grid(axis="y",color="#E2E7EC",lw=.5);ax.set_axisbelow(True)
    for ax in axes:
        for sp in ("top","right"): ax.spines[sp].set_visible(False)
    fig.tight_layout(h_pad=1.0)
    save(fig,"fig_contract_execution")


def network():
    folder=ROOT/"experiments/exp36_current_ac/results"
    planned=pd.read_csv(folder/"planned_reactive/summary.csv")
    realized=pd.read_csv(folder/"realized_reactive/summary.csv")
    methods={"temporal_risk":"Fixed-site risk", "spatial_cost":"Spatial cost", "joint_spatial_risk":r"\textbf{Joint spatial risk}"}
    lines=[r"\begin{table}[!t]",r"\centering",
      r"\caption{AC snapshot certification with fixed preventive active powers and bounded reactive/voltage recourse. Counts combine both estimators, all roles, and all connected outages. Unavailable parent schedules remain in each denominator.}",
      r"\label{tab:ac}",r"\footnotesize",r"\setlength{\tabcolsep}{4pt}",
      r"\begin{tabular}{@{}lrrr@{}}",r"\toprule",
      r"Method & Planned & Realized & Max. loading\\",r"\midrule"]
    for key,label in methods.items():
        p=planned[planned.method.eq(key)];r=realized[realized.method.eq(key)]
        load=max(p.max_apparent_loading.max(),r.max_apparent_loading.max())
        lines.append(f"{label} & {p.certified.sum()}/{p.declared_cells.sum()} & {r.certified.sum()}/{r.declared_cells.sum()} & {load:.3f}"+r"\\")
    lines+=[r"\bottomrule",r"\end{tabular}",r"\end{table}"]
    (TABLE/"network.tex").write_text("\n".join(lines)+"\n")


def integrity():
    x=pd.read_csv(ROOT/"experiments/exp34_independent_verification/results/paired_v3/declaration_attack_audit.csv").set_index("attack")
    labels={"runtime_limit_x2":r"Runtime limit $\times2$", "gpu_request_x2":r"GPU request $\times2$",
            "queue_window_plus8":"Queue window +8", "submit_time_minus8":"Release time $-8$",
            "duplicate_job_identity":"Repeated task identity", "predicted_energy_x2":r"Injected energy $\times2$",
            "predicted_power_x2":r"Injected power $\times2$", "raw_timelimit_x2":r"Untrusted raw limit $\times2$"}
    lines=[r"\begin{table}[!t]",r"\centering",
      r"\caption{Fixed-work declaration audit. Unchecked gain is extra credit before record validation. No request obtains positive extra authorized credit. Slot changes use 15-minute intervals.}",
      r"\label{tab:integrity}",r"\footnotesize",r"\setlength{\tabcolsep}{3.5pt}",
      r"\begin{tabular}{@{}lrl@{}}",r"\toprule",
      r"Request change & Gain (kWh) & Issuer check\\",r"\midrule"]
    for key,label in labels.items():
        r=x.loc[key];outcome="Rejected" if not r.accepted else "Canonical values"
        lines.append(f"{label} & {1000*r.unchecked_credit_gain_mwh:.3f} & {outcome}"+r"\\")
    lines += [r"\bottomrule",r"\end{tabular}",r"\end{table}"]
    (TABLE/"integrity.tex").write_text("\n".join(lines)+"\n")


def provenance():
    import hashlib
    def record(path):
        path = Path(path)
        return {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    v = ROOT / "experiments/exp34_independent_verification/results/state_v4"
    e = ROOT / "experiments/exp33_spatial_contract/results"
    a = ROOT / "experiments/exp36_current_ac/results"
    groups = [
        ([TABLE/"verification.tex", FIG/"fig_verification_frontier.pdf", FIG/"fig_verification_frontier.png"],
         [v/"summary_metrics.csv", v/"paired_confidence_intervals.csv"],
         "65-day evaluation_retrospective; primary Joint_0.75 vs TotalOnly_0.75; block_length=7",
         "nRMSE dimensionless; false/tail/under MWh converted to kWh/day; pooled F1"),
        ([TABLE/"execution.tex"], [e/"all_contract_cells.csv"],
         "closing_joint; all five methods and six day-network cells retained", "counts and seconds"),
        ([FIG/"fig_contract_execution.pdf", FIG/"fig_contract_execution.png"],
         [e/"all_contract_cells.csv", e/"closing_joint/trajectories/day114_nominal_joint_spatial_risk_realized.npz"],
         "closing_joint nominal day114; exact same admitted plan for full profile and cash ledger",
         "benchmark MW with K=10000; USD; x-axis hours from gate"),
        ([TABLE/"network.tex"], [a/"planned_reactive/summary.csv", a/"realized_reactive/summary.csv"],
         "all estimators, scenarios, roles, connected outages; missing parents retained", "complete-domain certified counts and apparent loading ratio"),
        ([TABLE/"integrity.tex"], [ROOT/"experiments/exp34_independent_verification/results/paired_v3/declaration_attack_audit.csv"],
         "all eight fixed-work post-issuance changes", "unchecked extra credit MWh converted to native kWh"),
    ]
    artifacts=[]
    for paths, sources, selection, units in groups:
        for path in paths:
            artifacts.append({**record(path), "sources":[record(q) for q in sources], "selection": selection, "units": units})
    report={"generator":record(Path(__file__).resolve()), "artifacts":artifacts,
            "data_table_source":record(ROOT/"experiments/exp34_independent_verification/results/online_v3/unit_and_source_audit.json"),
            "framework_diagram_source":record(FIG/"build_contract_diagrams.mjs")}
    (FIG/"revision_artifact_sources.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    verification()
    execution()
    network()
    integrity()
    provenance()
