"""Read-only release audit for the November Exp33--36 revision.

This module never trains a model, solves an experiment, compiles a manuscript,
or reuses the legacy aggregate audit as evidence. It writes only its own report.
Scientific performance targets are reported separately from evidence integrity.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any

import numpy as np
import pandas as pd


def sha256(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def true_values(series: pd.Series) -> pd.Series:
    return series.fillna(False).astype(str).str.lower().isin(["true","1","1.0"])


def json_safe(value: Any) -> Any:
    """Keep machine reports strict JSON even when a diagnostic is undefined."""
    if isinstance(value,dict):return {str(key):json_safe(item) for key,item in value.items()}
    if isinstance(value,(list,tuple)):return [json_safe(item) for item in value]
    if isinstance(value,np.ndarray):return json_safe(value.tolist())
    if isinstance(value,np.generic):return json_safe(value.item())
    if isinstance(value,float) and not np.isfinite(value):return None
    if isinstance(value,Path):return str(value)
    return value


class ReleaseAudit:
    def __init__(self, root: Path):
        self.root=root.resolve();self.checks=[];self.sources={};self.paper_files=[]

    def record(self, key: str, category: str, ok: bool | None, observed: Any,
               expected: Any=None, required: bool=True) -> None:
        self.checks.append(dict(id=key,category=category,status="warning" if ok is None else "pass" if ok else "fail",
                                required=required,observed=observed,expected=expected))

    def path(self, relative: str) -> Path:
        path=self.root/relative
        if path.exists() and path.is_file():self.sources[relative]=sha256(path)
        return path

    def compare_hashes(self, mapping: dict, base: Path | None=None) -> list[dict]:
        records=[]
        for name,expected in mapping.items():
            path=(base or self.root)/name
            actual=sha256(path) if path.is_file() else None
            records.append(dict(path=str(path.relative_to(self.root)),expected=expected,actual=actual,matches=actual==expected))
        return records

    def exp33(self) -> None:
        prefix="experiments/exp33_spatial_contract";base=self.root/prefix
        frame=pd.read_csv(self.path(prefix+"/results/all_contract_cells.csv"))
        meta=read_json(self.path(prefix+"/results/evidence_manifest.json"))
        self.record("exp33.complete_cells","evidence",len(frame)==200==meta.get("cells"),len(frame),200)
        self.record("exp33.unique_global_cells","evidence",frame.global_cell.nunique()==len(frame),frame.global_cell.nunique(),len(frame))
        required=["evidence_suite","global_cell","method","regime","day","success","realized_label_coverage","full_strict_realized_admitted"]
        missing=[col for col in required if col not in frame]
        self.record("exp33.metadata_columns","evidence",not missing,missing,[])
        self.record("exp33.union_scope","evidence","union of distinct" in meta.get("scope",""),meta.get("scope"),"Distinct protocols retain their paired-comparison domains")
        current=sha256(base/"results/all_contract_cells.csv")
        self.record("exp33.union_hash","code",current==meta.get("all_cells_sha256"),current,meta.get("all_cells_sha256"))
        feasible=true_values(frame.success);optimal=true_values(frame.optimal)
        gaps=pd.to_numeric(frame.loc[feasible,"mip_gap"],errors="coerce")
        optimum_ok=int(feasible.sum())==135 and optimal.equals(feasible) and (frame.loc[feasible,"status"]==0).all() and gaps.notna().all() and (gaps.abs()<=1e-12).all()
        self.record("exp33.feasible_optimal_denominator","evidence",optimum_ok,dict(feasible=int(feasible.sum()),optimal=int(optimal.sum()),largest_gap=float(gaps.max()),infeasible=int((frame.status==2).sum())),"135 feasible proven optima and 65 infeasible cells; numerical gaps <=1e-12")
        records=self.compare_hashes(meta.get("input_hashes",{}),base)
        self.record("exp33.input_hashes","code",bool(records) and all(r["matches"] for r in records),records)
        if not missing:
            complete=int((frame.realized_label_coverage==1).sum())
            strict=int(true_values(frame.full_strict_realized_admitted).sum())
            self.record("exp33.recorded_denominators","evidence",complete==meta.get("complete_realized_labels") and strict==meta.get("strict_realized_admissions"),
                        dict(complete_labels=complete,strict_realized_admissions=strict),dict(complete_labels=meta.get("complete_realized_labels"),strict_realized_admissions=meta.get("strict_realized_admissions")))
        frozen=[]
        for path in sorted((base/"results").glob("*/protocol_freeze.json")):
            doc=read_json(path)
            frozen.extend(self.compare_hashes(doc.get("sources",{})))
        self.record("exp33.frozen_source_hashes","code",bool(frozen) and all(r["matches"] for r in frozen),frozen)
        certificate_path=base/"results/capacity_quote/quote_domain_certificates.csv"
        if certificate_path.exists():
            certificates=pd.read_csv(certificate_path)
            consistent=(certificates.exact_baseline_mse_mw2>certificates.unchanged_accuracy_budget_mw2)
            self.record("exp33.fixed_accuracy_domain_certificate","evidence",len(certificates)==8 and consistent.all() and true_values(certificates.quote_domain_empty).all(),
                        dict(cells=len(certificates),mse_exceeds_fixed_budget=int(consistent.sum()),oracle_calls=int(certificates.feasibility_oracle_calls.sum())),"Eight retained joint-reference cells; fixed MSE excludes every service quote")

    def exp34(self) -> None:
        prefix="experiments/exp34_independent_verification";base=self.root/prefix
        audit=read_json(self.path(prefix+"/results/reproducibility_audit.json"))
        records=self.compare_hashes(audit["source_sha256"])
        code=[r for r in records if not r["path"].startswith("paper/")]
        manuscript=[r for r in records if r["path"].startswith("paper/")]
        self.record("exp34.current_code_hashes","code",all(r["matches"] for r in code),code)
        self.record("exp34.manuscript_snapshot_hash","manuscript",True if all(r["matches"] for r in manuscript) else None,manuscript,required=False)
        protocols=self.compare_hashes(audit["protocol_sha256"])
        self.record("exp34.protocol_hashes","code",all(r["matches"] for r in protocols),protocols)
        online=pd.read_csv(self.path(prefix+"/results/online_v3/fit_availability_audit.csv"))
        state=pd.read_csv(self.path(prefix+"/results/state_v4/fit_availability_audit.csv"))
        origins=state.cutoff_seconds-state.gate_day*86400
        origin=float(origins.iloc[0])
        self.record("exp34.common_source_clock","evidence",np.allclose(origins,origin,atol=1e-8,rtol=0),origin,"One source-relative origin for all update gates")
        bad_online=online[online.last_label_available_seconds>origin+online.gate*86400+1e-8]
        bad_state=state[state.last_label_available_seconds>state.cutoff_seconds+1e-8]
        validation=pd.read_csv(self.path(prefix+"/results/online_v3/calibration_profiles_jobs.csv"))
        late=int((validation.time_end>origin+56*86400).sum())
        self.record("exp34.causal_label_availability","evidence",bad_online.empty and bad_state.empty and late==0,
                    dict(online_fits=len(online),state_fits=len(state),late_online=len(bad_online),late_state=len(bad_state),late_validation=late,validation_jobs=len(validation)),"All fitting/selection labels completed by their gate")
        interface=read_json(self.path(prefix+"/results/state_v4/curve_interface.json"))
        curves=self.compare_hashes({"pending_job_curves.csv":interface["curve_sha256"],"calibration_pending_job_curves.csv":interface["calibration_curve_sha256"]},base/"results/state_v4")
        self.record("exp34.curve_interface_hashes","code",all(r["matches"] for r in curves),curves)
        daily=pd.read_csv(self.path(prefix+"/results/state_v4/daily_metrics.csv"))
        daily=daily[daily.split=="evaluation_retrospective"]
        days={method:sorted(group.day.unique().tolist()) for method,group in daily.groupby("method")}
        self.record("exp34.same_65_days","evidence",bool(days) and all(v==list(range(56,121)) for v in days.values()),{k:len(v) for k,v in days.items()},65)
        summary=pd.read_csv(self.path(prefix+"/results/state_v4/summary_metrics.csv"))
        main=summary[summary.split=="evaluation_retrospective"].set_index("method")
        errors=[]
        for method,group in daily.groupby("method"):
            denominator=(group.paid_credit_mwh+group.true_response_mwh).sum()
            pooled=2*group.overlap_mwh.sum()/denominator if denominator>0 else np.nan
            if not np.isclose(pooled,main.loc[method,"f1"],atol=1e-10,equal_nan=True):errors.append(method)
        self.record("exp34.pooled_f1_definition","evidence",not errors,errors,[])
        result=read_json(self.path(prefix+"/results/state_v4/run.json"))
        self.record("exp34.identical_paired_outcomes","evidence",result.get("identical_outcomes_to_paired_v3") is True,result.get("identical_outcomes_to_paired_v3"),True)
        ci=pd.read_csv(self.path(prefix+"/results/state_v4/paired_confidence_intervals.csv"))
        self.record("exp34.block_interval_domain","evidence",set(ci.bootstrap_scheme)=={"moving_block_7_primary","iid_day_sensitivity"} and (ci.loc[ci.bootstrap_scheme=="moving_block_7_primary","block_length"]==7).all(),ci.bootstrap_scheme.value_counts().to_dict())
        self.record("exp34.saved_dedicated_tests","code",audit.get("test_passed") is True and audit.get("test_count")==15,dict(count=audit.get("test_count"),passed=audit.get("test_passed")),"15 passing dedicated tests at matching source hashes")
        selected=main.loc["Joint_0.75"]
        comparators=main.loc[["HistoricalState","DeclarationRidgeState","ExtraTreesState","PhysicalHGBState","ConditionalWorkCurve","MeterPersistence","SingleProjection","TotalOnly_0.75"]]
        comparisons={metric:bool((selected[metric]<=comparators[metric]+1e-12).all()) for metric in ["nrmse","mean_false_credit_mwh","tail90_false_credit_mwh","mean_under_credit_mwh"]}
        comparisons["f1"]=bool((selected.f1>=comparators.f1-1e-12).all())
        self.record("science.f1_target","science",.9<float(selected.f1)<1.,float(selected.f1),"0.9 < pooled F1 < 1")
        self.record("science.all_metric_dominance","science",all(comparisons.values()),comparisons,"Primary Joint policy at least as good as all matched baselines in each original metric")

    def exp35(self) -> None:
        prefix="experiments/exp35_network_transfer/results/final";base=self.root/prefix
        frame=pd.read_csv(self.path(prefix+"/transfer_results.csv"));summary=read_json(self.path(prefix+"/summary.json"))
        evaluated=int((frame.status=="evaluated").sum())
        self.record("exp35.complete_domain","evidence",len(frame)==200==summary.get("expected_cells") and evaluated==96==summary.get("evaluated_cells"),dict(cells=len(frame),evaluated=evaluated,statuses=frame.status.value_counts(dropna=False).astype(int).to_dict()),dict(cells=200,evaluated=96))
        self.record("exp35.unique_cells","evidence",not frame.duplicated(["cell","background"]).any(),int(frame.duplicated(["cell","background"]).sum()),0)
        self.record("exp35.result_hash","code",sha256(base/"transfer_results.csv")==summary.get("result_sha256"),sha256(base/"transfer_results.csv"),summary.get("result_sha256"))
        freeze=read_json(self.path(prefix+"/frozen_inputs.json"));source=self.root/"experiments/exp33_spatial_contract/results/final"
        profiles=self.compare_hashes(freeze.get("profile_hashes",{}),source/"trajectories")
        self.record("exp35.source_profiles","code",bool(profiles) and all(r["matches"] for r in profiles),profiles)
        source_records=self.compare_hashes({
            "scoring_manifest.json":freeze.get("source_scoring_manifest_sha256"),
            "scored_results.csv":freeze.get("source_scored_results_sha256"),
            "planning_results.csv":freeze.get("source_planning_results_sha256")},source)
        self.record("exp35.source_ledgers","code",all(r["matches"] for r in source_records),source_records)
        observed=frame.loc[frame.status=="evaluated","credible_outages"]
        self.record("exp35.connected_outage_domain","evidence",bool(len(observed)) and (observed==37).all(),sorted(observed.unique().tolist()),[37])

    def exp36(self) -> None:
        base=self.root/"experiments/exp36_current_ac/results"
        for layer,count in [("planned",5040),("realized",1008),("planned_reactive",5040),("realized_reactive",1008)]:
            folder=base/layer
            if not (folder/"summary.json").exists():
                self.record("exp36."+layer+".availability","evidence",None,"not completed",required=False);continue
            summary=read_json(folder/"summary.json");frame=pd.read_csv(folder/"ac_cell_results.csv")
            parent=base/("planned" if layer.startswith("planned") else "realized")
            domain=pd.read_csv(parent/"common_domain_manifest.csv")
            key=["parent_id","scenario","role","snapshot","outage"]
            actual=set(map(tuple,frame[key].astype(str).to_numpy()));expected=set(map(tuple,domain[key].astype(str).to_numpy()))
            self.record("exp36."+layer+".fixed_domain","evidence",len(frame)==count==summary.get("declared_ac_cells") and actual==expected and len(actual)==len(frame) and frame.parent_id.nunique()==36,dict(rows=len(frame),unique=len(actual),domain_rows=len(domain),parents=frame.parent_id.nunique()),dict(rows=count,parents=36))
            partition=int(summary.get("certified",0))+int(summary.get("converged_limit_violation",0))+int(summary.get("numerical_unknown",0))+int(summary.get("unavailable",0))
            self.record("exp36."+layer+".outcome_denominator","evidence",partition==count,dict(certified=summary.get("certified"),limit_violation=summary.get("converged_limit_violation"),unknown=summary.get("numerical_unknown"),unavailable=summary.get("unavailable"),total=partition),count)
            columns={"certified":"certificate_success","converged_limit_violation":"limit_violation","numerical_unknown":"numerical_unknown","unavailable":"unavailable"}
            observed_counts={name:int(true_values(frame[col]).sum()) for name,col in columns.items()}
            mutually_exclusive=np.column_stack([true_values(frame[col]).to_numpy() for col in columns.values()]).sum(axis=1)
            self.record("exp36."+layer+".row_outcomes","evidence",all(observed_counts[name]==summary.get(name) for name in columns) and (mutually_exclusive==1).all(),observed_counts,"One exhaustive outcome per declared cell and agreement with summary")
            hashes=self.compare_hashes(summary.get("output_hashes",{}),folder)
            self.record("exp36."+layer+".output_hashes","code",bool(hashes) and all(r["matches"] for r in hashes),hashes)
            manifest=folder/("protocol_freeze.json" if layer.endswith("reactive") else "input_freeze.json")
            key_hash="protocol_freeze_sha256" if layer.endswith("reactive") else "input_freeze_sha256"
            self.record("exp36."+layer+".input_freeze_hash","code",sha256(manifest)==summary.get(key_hash),sha256(manifest),summary.get(key_hash))
            sources=self.compare_hashes(read_json(manifest).get("source_sha256",{}))
            self.record("exp36."+layer+".source_hashes","code",bool(sources) and all(r["matches"] for r in sources),sources)

    def expand_tex(self, path: Path, active: tuple[Path,...]=()) -> str:
        path=path.resolve()
        if path in active:raise ValueError("Recursive TeX input cycle: "+str(path))
        if not path.exists():raise FileNotFoundError(path)
        self.paper_files.append(path)
        self.sources[str(path.relative_to(self.root))]=sha256(path)
        text=re.sub(r"(?<!\\)%[^\n]*","",path.read_text())
        def expand(match):
            name=match.group(1);name=name if Path(name).suffix else name+".tex"
            candidate=self.root/"paper"/name
            if not candidate.exists():candidate=path.parent/name
            return self.expand_tex(candidate,active+(path,))
        return re.sub(r"\\(?:input|include)\s*\{([^}]+)\}",expand,text)

    def manuscript(self) -> None:
        text=self.expand_tex(self.root/"paper/main.tex")
        self.record("paper.recursive_inputs","manuscript",True,[str(p.relative_to(self.root)) for p in self.paper_files])
        labels=re.findall(r"\\label\{([^}]+)\}",text);counts=Counter(labels)
        refs=[]
        for value in re.findall(r"\\(?:eqref|ref|autoref|cref|Cref)\{([^}]+)\}",text):refs.extend(x.strip() for x in value.split(","))
        for first,last in re.findall(r"\\(?:ref|eqref)\{([^}]+)\}[\s()~]*(?:--|–)[\s()~]*\\(?:ref|eqref)\{([^}]+)\}",text):
            if first in labels and last in labels:
                lo,hi=sorted([labels.index(first),labels.index(last)]);refs.extend(labels[lo:hi+1])
        self.record("paper.unique_labels","manuscript",all(n==1 for n in counts.values()),{k:v for k,v in counts.items() if v>1},{})
        self.record("paper.resolved_references","manuscript",not (set(refs)-set(labels)),sorted(set(refs)-set(labels)),[])
        unreferenced=[name for name in labels if name.startswith(("eq:","fig:","tab:")) and name not in refs]
        self.record("paper.cited_equations_figures_tables","manuscript",not unreferenced,unreferenced,[])
        for environment in ["figure","table"]:
            blocks=re.findall(r"\\begin\{"+environment+r"\*?\}(.*?)\\end\{"+environment+r"\*?\}",text,re.S)
            missing=[i for i,b in enumerate(blocks) if not re.search(r"\\caption(?:\[[^]]*\])?\{",b) or "\\label{" not in b]
            self.record("paper."+environment+"_captions_labels","manuscript",not missing,dict(count=len(blocks),missing=missing))
            if environment=="table":self.record("paper.table_count","manuscript",len(blocks)<=5,len(blocks),"at most5")
        citations=[]
        for group in re.findall(r"\\cite\w*\*?(?:\[[^]]*\])*\{([^}]+)\}",text):citations.extend(k.strip() for k in group.split(","))
        bibpath=self.path("paper/references.bib");bibkeys=set(re.findall(r"@\w+\s*\{\s*([^,\s]+)",bibpath.read_text()))
        self.record("paper.citation_count","manuscript",30<=len(set(citations))<=35,len(set(citations)),"30--35 unique cited works")
        self.record("paper.citations_exist","manuscript",not (set(citations)-bibkeys),sorted(set(citations)-bibkeys),[])
        abstract=re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}",text,re.S)
        abstract_text=abstract.group(1) if abstract else ""
        abstract_text=re.sub(r"\$.*?\$"," ",abstract_text,flags=re.S)
        words=re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*",re.sub(r"\\[A-Za-z]+(?:\{[^}]*\})?"," ",abstract_text))
        self.record("paper.abstract_words","manuscript",150<=len(words)<=200,len(words),"150--200")
        pdf=self.root/"paper/main.pdf";pages=None;pdf_error=None
        try:
            info=subprocess.run(["pdfinfo",str(pdf)],capture_output=True,text=True,timeout=10,check=True).stdout
            pages=int(re.search(r"^Pages:\s*(\d+)",info,re.M).group(1))
        except Exception as error:pdf_error=str(error)
        self.record("paper.pdf_page_limit","manuscript",pages is not None and pages<=10,dict(pages=pages,error=pdf_error),"at most10")
        assets=[];missing=[]
        for name in re.findall(r"\\includegraphics(?:\[[^]]*\])?\{([^}]+)\}",text):
            target=self.root/"paper"/name
            options=[target] if target.suffix else [target.with_suffix(ext) for ext in [".pdf",".png",".jpg",".eps"]]
            found=next((p for p in options if p.is_file()),None)
            if found:assets.append(str(found.relative_to(self.root)))
            else:missing.append(name)
        self.record("paper.figure_assets_exist","manuscript",not missing,dict(assets=assets,missing=missing))
        build_manifest=self.path("paper/build_manifest.json")
        if build_manifest.exists():
            build=read_json(build_manifest);entries=build.get("inputs",[])
            if isinstance(entries,dict):entries=[dict(path=key,sha256=value) for key,value in entries.items()]
            registered={entry["path"]:entry.get("sha256") for entry in entries if entry.get("path")}
            records=self.compare_hashes(registered)
            required={str(p.relative_to(self.root)) for p in self.paper_files}|{"paper/references.bib"}|set(assets)
            for name in re.findall(r"\\documentclass(?:\[[^]]*\])?\{([^}]+)\}",text):
                local=self.root/"paper"/(name+".cls")
                if local.exists():required.add(str(local.relative_to(self.root)))
            for name in re.findall(r"\\bibliographystyle\{([^}]+)\}",text):
                local=self.root/"paper"/(name+".bst")
                if local.exists():required.add(str(local.relative_to(self.root)))
            absent=sorted(required-set(registered));pdf_meta=build.get("pdf",{})
            pdf_good=pdf.exists() and pdf_meta.get("path")=="paper/main.pdf" and pdf_meta.get("sha256")==sha256(pdf) and pdf_meta.get("pages")==pages
            good=pdf_good and bool(records) and all(record["matches"] for record in records) and not absent
            self.record("paper.pdf_current_to_inputs","manuscript",good,dict(method="content-addressed build manifest",pdf_matches=pdf_good,inputs=records,unregistered=absent,toolchain=build.get("toolchain")),"PDF and all declared/required build inputs match their frozen hashes")
            figure_records=[record for record in records if record["path"] in assets]
            self.record("paper.pdf_current_to_figures","manuscript",pdf_good and len(figure_records)==len(set(assets)) and all(record["matches"] for record in figure_records),dict(method="content-addressed build manifest",figures=figure_records))
        else:
            newest=max([p.stat().st_mtime for p in self.paper_files]+[bibpath.stat().st_mtime])
            self.record("paper.pdf_current_to_inputs","manuscript",pdf.exists() and pdf.stat().st_mtime+1>=newest,dict(method="mtime fallback; no build manifest",pdf_mtime=pdf.stat().st_mtime if pdf.exists() else None,newest_input_mtime=newest))
            newest_asset=max([self.root.joinpath(name).stat().st_mtime for name in assets],default=0)
            self.record("paper.pdf_current_to_figures","manuscript",pdf.exists() and pdf.stat().st_mtime+1>=newest_asset,dict(method="mtime fallback; no build manifest",pdf_mtime=pdf.stat().st_mtime if pdf.exists() else None,newest_figure_mtime=newest_asset))
        if pdf.exists():self.sources["paper/main.pdf"]=sha256(pdf)
        self.numeric_provenance(text,assets)

    def numeric_provenance(self, text: str, assets: list[str]) -> None:
        # Independently compare the actual numeric rows, including MWh->kWh.
        path=self.root/"paper/tables/verification.tex"
        if path.exists():
            data=pd.read_csv(self.root/"experiments/exp34_independent_verification/results/state_v4/summary_metrics.csv")
            data=data[data.split=="evaluation_retrospective"].set_index("method")
            methods=["HistoricalState","DeclarationRidgeState","ExtraTreesState","PhysicalHGBState","ConditionalWorkCurve","MeterPersistence","SingleProjection","TotalOnly_0.75","Joint_0.75"]
            cols=["nrmse","mean_false_credit_mwh","tail90_false_credit_mwh","mean_under_credit_mwh","f1"]
            lines=[line for line in path.read_text().splitlines() if "&" in line and re.search(r"&\s*(?:\\textbf\{)?\d",line)]
            parsed=[]
            for line in lines:
                values=[]
                for cell in line.split("&")[1:]:
                    match=re.search(r"[-+]?\d+(?:\.\d+)?",cell)
                    if match:values.append(float(match.group()))
                parsed.append(values)
            expected=data.loc[methods,cols].to_numpy().copy();expected[:,1:4]*=1000
            ok=len(parsed)==len(methods) and all(len(v)==5 for v in parsed)
            ok=ok and bool(np.allclose(np.array(parsed),np.round(expected,3),atol=1e-12))
            self.record("paper.verification_table_numbers","provenance",ok,dict(rows=len(parsed),source="state_v4/summary_metrics.csv",scale="MWh/day multiplied by1000"),"Nine specified method rows rounded to3 decimals")
        else:self.record("paper.verification_table_numbers","provenance",False,"missing verification table")
        manifest=self.root/"paper/figures/revision_artifact_sources.json"
        if not manifest.exists():
            self.record("paper.generated_artifact_provenance","provenance",False,"revision_artifact_sources.json missing","Artifact and data-source hashes for generated result figures/tables")
            return
        document=read_json(manifest);entries=document.get("artifacts",document)
        support=[document.get(key,{}) for key in ["generator","data_table_source","framework_diagram_source"]]
        support_records=self.compare_hashes({entry["path"]:entry["sha256"] for entry in support if "path" in entry and "sha256" in entry})
        self.record("paper.artifact_generators_and_unit_source","provenance",len(support_records)==3 and all(r["matches"] for r in support_records),support_records)
        if isinstance(entries,dict):entries=[dict(value,path=key) if isinstance(value,dict) else dict(path=key,sources=value) for key,value in entries.items()]
        checks=[];registered=set()
        for item in entries:
            name=item.get("path") or item.get("artifact") or item.get("file")
            if not name:continue
            registered.add(name);path=self.root/name
            expected=item.get("sha256") or item.get("artifact_sha256")
            actual=sha256(path) if path.is_file() else None
            sources=item.get("sources",[])
            if isinstance(sources,dict):sources=[dict(path=k,sha256=v) for k,v in sources.items()]
            source_records=[]
            for source in sources:
                if isinstance(source,str):source=dict(path=source)
                sname=source.get("path") or source.get("file");sp=self.root/sname if sname else None
                sh=sha256(sp) if sp and sp.is_file() else None
                source_records.append(dict(path=sname,matches=sh is not None and sh==source.get("sha256")))
            checks.append(dict(path=name,artifact_matches=expected is not None and actual==expected,sources=source_records,
                               sources_match=bool(source_records) and all(s["matches"] for s in source_records)))
        numeric_assets=[a for a in assets if Path(a).stem not in ["fig0_framework","fig_method_detail"]]
        tables=[str(p.relative_to(self.root)) for p in self.paper_files if p.parent.name=="tables"]
        absent=sorted(set(numeric_assets+tables)-registered)
        good=bool(checks) and all(c["artifact_matches"] and c["sources_match"] for c in checks) and not absent
        self.record("paper.generated_artifact_provenance","provenance",good,dict(artifacts=checks,unregistered=absent))

    def tests(self) -> None:
        paths={name:len(list((self.root/name).glob("test_*.py"))) for name in ["tests","code/tests"]}
        self.record("tests.explicit_discovery_roots","code",all(n>0 for n in paths.values()),dict(files=paths,command="PYTHONPATH=code/src:vendor python -m pytest -q tests code/tests"),"Both project test directories; exclude vendored tests")
        log=self.path("reports/reproducibility/nov27_pytest.log")
        if log.exists():
            text=log.read_text();matches=re.findall(r"(\d+) passed(?:, ([^\n]*))? in ([\d.]+)s",text)
            failures=re.findall(r"\d+ (?:failed|error|errors)",text)
            self.record("tests.saved_regression_result","code",bool(matches) and not failures,dict(summary=matches[-1] if matches else None,failures=failures,scope="Saved execution log; this audit does not execute tests again"),"Passing explicit project test suite")
        else:self.record("tests.saved_regression_result","code",None,"No saved regression log",required=False)

    def run(self) -> dict:
        for name,operation in [("exp33",self.exp33),("exp34",self.exp34),("exp35",self.exp35),("exp36",self.exp36),("paper",self.manuscript),("tests",self.tests)]:
            try:operation()
            except Exception as error:self.record(name+".audit_exception","manuscript" if name=="paper" else "evidence",False,str(error))
        def category_pass(categories):
            rows=[c for c in self.checks if c["category"] in categories and c["required"]]
            return bool(rows) and all(c["status"]=="pass" for c in rows)
        return json_safe(dict(schema_version="nov27-current-revision-v1",created_at_utc=datetime.now(timezone.utc).isoformat(),root=str(self.root),
                    scope="Current Exp33--36 evidence and recursively included manuscript only; legacy448-check audit is not counted.",
                    read_only_actions="No training, experiment solves, pytest execution, LaTeX compilation, or source mutation.",
                    evidence_code_integrity_pass=category_pass({"evidence","code"}),manuscript_integrity_pass=category_pass({"manuscript","provenance"}),
                    scientific_performance_targets_met=category_pass({"science"}),publication_acceptance_assessed=False,
                    checks=self.checks,checked_file_sha256=self.sources,auditor_sha256=sha256(Path(__file__)),
                    warning="Passing integrity checks does not establish scientific dominance, prospective generalization, or journal acceptance."))


def run_audit(root: Path | str, output_dir: Path | str | None=None) -> dict:
    """Audit saved evidence, write JSON/Markdown reports, and return the report.

    The integrity and scientific-target flags remain separate. Callers choose
    their exit policy; a scientific performance shortfall never raises here.
    """
    root=Path(root).resolve()
    if not (root/"paper").exists() and (root/"ai_dc_dr_verification_tsg_complete/paper").exists():root/= "ai_dc_dr_verification_tsg_complete"
    result=ReleaseAudit(root).run();output=Path(output_dir) if output_dir else root/"reports/reproducibility";output.mkdir(parents=True,exist_ok=True)
    target=output/"nov27_revision_audit.json";target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    lines=["# November current-revision release audit","",f"Evidence/code integrity: **{result['evidence_code_integrity_pass']}**.",
           f"Manuscript/source integrity: **{result['manuscript_integrity_pass']}**.",f"Scientific performance targets met: **{result['scientific_performance_targets_met']}**.","",result["scope"],"",result["warning"],"",
           "| Check | Domain | Status |","|---|---|---|"]
    lines.extend(f"| {c['id']} | {c['category']} | {c['status']} |" for c in result["checks"])
    lines.extend(["","## Items requiring attention",""])
    for c in result["checks"]:
        if c["status"]!="pass":lines.extend([f"### {c['id']} ({c['status']})","",json.dumps(c["observed"],ensure_ascii=False,indent=2),""])
    (output/"nov27_revision_audit.md").write_text("\n".join(lines).rstrip()+"\n")
    return result


def main(argv: list[str] | None=None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.cwd(),help="Project root (outer repository root is also accepted)")
    parser.add_argument("--output-dir",type=Path,default=None)
    parser.add_argument("--strict",action="store_true",help="Exit1 when evidence or manuscript integrity fails; scientific outcomes remain separate")
    parser.add_argument("--require-scientific-targets",action="store_true",help="Additionally exit2 if the explicit F1/dominance targets are unmet")
    args=parser.parse_args(argv);result=run_audit(args.root,args.output_dir)
    target=(args.output_dir or Path(result["root"])/"reports/reproducibility")/"nov27_revision_audit.json"
    print(json.dumps({"report":str(target),"checks":len(result["checks"]),"evidence_code_integrity_pass":result["evidence_code_integrity_pass"],"manuscript_integrity_pass":result["manuscript_integrity_pass"],"scientific_performance_targets_met":result["scientific_performance_targets_met"]},indent=2))
    if args.strict and not(result["evidence_code_integrity_pass"] and result["manuscript_integrity_pass"]):return 1
    if args.require_scientific_targets and not result["scientific_performance_targets_met"]:return 2
    return 0


if __name__=="__main__":raise SystemExit(main())
