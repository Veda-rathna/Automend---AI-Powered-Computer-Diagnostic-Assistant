"""
Unified experiment runner.

    python manage.py run_research_experiment --config research/experiments/experiment_config.yaml
    python manage.py run_research_experiment --method all --split test --llm-chain gemini,local

Writes (never overwriting; each run gets a new experiment_id directory):
    research/results/raw/<id>/manifest.json      reproducibility metadata
    research/results/raw/<id>/config.json        resolved configuration
    research/results/raw/<id>/predictions.jsonl  one record per scenario x method, failures included
    research/results/metrics/<id>.json
    research/results/statistical_analysis/<id>.json
    research/results/reports/<id>.md
"""

from __future__ import annotations

import json
import os
import platform
import random
import subprocess
import time
import tracemalloc
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import psutil

from . import SCHEMA_VERSION
from .agents import PROMPT_VERSION, make_single_llm, make_specialists
from .dataset import Scenario, file_sha256, load_jsonl, validate_dataset
from .devl import DEVL_VERSION, DeterministicVerifier
from .llm_verifier import LLM_VERIFIER_VERSION, VERIFIER_PROMPT_VERSION, LLMVerifier
from .interfaces import AgentRunStatus, OrchestrationResult, OrchestratorConfig
from .metrics import METRIC_DEFINITIONS, compute_all
from .orchestrator import Orchestrator, run_method_a, run_method_b
from .providers import MockLLMProvider, ProviderSpec, ResilientLLM, default_chain_from_env
from .recommendation import RecommendationAgent
from .rules import RuleEngine, RuleSet
from .schemas import FaultLabel, VerificationAction
from .stats import compare_methods

RUNNER_VERSION = "runner-1.0"
REPO_ROOT = Path(__file__).resolve().parents[2]

METHODS = {
    "A_rules": "Rule-based baseline",
    "B_single_llm": "Single LLM, all telemetry, one call",
    "C_multi_agent": "Specialist agents + orchestrator, no verification (= Ablation 1)",
    "D_automend": "Specialist agents + orchestrator + deterministic DEVL + evidence-gated recommendations "
                  "(= Ablation 2)",
    "ABL3_D_llm_verifier": "Method D with the DEVL replaced by an LLM-only verifier (Ablation 3)",
    "ABL4_D_hybrid": "Method D with rule fallback when all LLM providers fail (hybrid vs cloud-only, Ablation 4)",
}
PENDING_METHODS: Dict[str, str] = {}
VERIFIER_METHODS = ("D_automend", "ABL3_D_llm_verifier", "ABL4_D_hybrid")

DEFAULT_CONFIG: Dict[str, Any] = {
    "experiment_name": "main_comparison",
    "dataset": "research/dataset/processed/automend_pc_v0.1.0.jsonl",
    "splits": "research/dataset/splits/automend_pc_v0.1.0_splits.json",
    "split": "test",
    "seed": 20261210,
    "methods": ["A_rules", "B_single_llm", "C_multi_agent", "D_automend"],
    "llm": {"chain": ["gemini", "local"], "timeout_s": 60, "max_retries": 2, "backoff_base_s": 1.0,
            "temperature": 0.0, "max_tokens": 2000},
    "orchestrator": {"agent_timeout_s": 90, "max_llm_calls_per_scenario": 6, "run_agents_in_parallel": False},
    "bootstrap_samples": 2000,
    "output_root": "research/results",
    "include_user_report": True,
}


def _mock_normal(prompt: str) -> str:
    return json.dumps({"findings": [{"diagnostic_category": "none", "fault_label": "normal", "finding_type": "normal",
                                     "severity": "none", "confidence": 0.5, "claims": [], "limitations": [],
                                     "recommended_actions": [], "requires_human_review": False}]})


def build_chain(names: List[str]) -> List[ProviderSpec]:
    chain: List[ProviderSpec] = []
    for n in names:
        if n == "mock_normal":   # pipeline test only: always answers 'normal'
            chain.append(ProviderSpec("mock_normal", lambda: MockLLMProvider([_mock_normal], "mock_normal"), "mock"))
        elif n == "mock_fail":   # pipeline test only: always fails
            chain.append(ProviderSpec("mock_fail", lambda: MockLLMProvider([ConnectionError("mock unavailable")],
                                                                           "mock_fail"), "mock"))
        else:
            os.environ["RESEARCH_LLM_CHAIN"] = n
            chain += default_chain_from_env()
    return chain


def _git(*args) -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True,
                              timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _versions() -> Dict[str, str]:
    out = {}
    for pkg in ("Django", "djangorestframework", "numpy", "scipy", "psutil", "google-generativeai", "PyYAML",
                "pytest"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            out[pkg] = "not installed"
    return out


def _claims_for(res: OrchestrationResult, rules: RuleSet, snapshot) -> List[Dict[str, Any]]:
    ver = {v.finding_id: v for v in res.verification}
    out = []
    for f in res.aggregated_findings:
        v = ver.get(f.finding_id)
        rejected = bool(v and v.action == VerificationAction.REJECT)
        cstat = {cv.claim_id: cv.status.value for cv in v.claim_verifications} if v else {}
        claims = f.claims or []
        items = [(c.claim_id, c.fault_label.value, c.evidence_ids) for c in claims] or \
                [("IMPLICIT", f.fault_label.value, [])]
        for cid, label, eids in items:
            if label in {lb.value for lb in rules.labels}:
                relevant = set(rules.relevant_metrics(FaultLabel(label)))
            else:  # 'normal' may cite any metric
                relevant = {e.metric for e in snapshot.evidence}
            cites = any(snapshot.by_id(i) is not None and snapshot.by_id(i).available
                        and snapshot.by_id(i).metric in relevant for i in eids)
            out.append({"finding_id": f.finding_id, "agent": f.agent_name, "claim_id": cid, "label": label,
                        "evidence_ids": list(eids), "cites_available_relevant_evidence": cites,
                        "verifier_status": cstat.get(cid) if v else None, "rejected": rejected})
    return out


def _prediction(sc: Scenario, method: str, res: Optional[OrchestrationResult], wall_ms: float, cpu_ms: float,
                peak_kb: float, rules: RuleSet, error: str = "") -> Dict[str, Any]:
    gt = sc.raw["ground_truth"]
    base = {"scenario_id": sc.id, "method": method, "data_source": sc.source, "variant": sc.raw.get("variant"),
            "gt_label": gt["label"], "gt_severity": gt["severity"],
            "gt_supported_labels": gt.get("supported_labels", []), "latency_ms": round(wall_ms, 2),
            "cpu_time_ms": round(cpu_ms, 2), "peak_python_alloc_kb": round(peak_kb, 1),
            "timestamp": datetime.now(timezone.utc).isoformat(), "has_verifier": method in VERIFIER_METHODS}
    if res is None:
        return {**base, "status": "failed", "final_label": "FAILED", "final_severity": None, "error": error,
                "claims": [], "recommendations": [], "agent_runs": [], "providers": [], "llm_calls": 0}
    runs = [r for r in res.agent_runs if r.status is not AgentRunStatus.SKIPPED]
    ok = any(r.status is AgentRunStatus.OK for r in runs)
    pt = [r.prompt_tokens for r in runs if r.prompt_tokens is not None]
    ct = [r.completion_tokens for r in runs if r.completion_tokens is not None]
    llm_lat = [r.llm_latency_ms for r in runs if r.llm_latency_ms is not None]
    escalated = any(v.action == VerificationAction.ESCALATE for v in res.verification) or \
        any(f.requires_human_review for f in res.aggregated_findings) or \
        any(r.get("requires_human_review") for r in res.recommendations)
    return {**base, "status": "ok" if ok else "failed", "final_label": res.final_label,
            "final_severity": res.final_severity, "error": "; ".join(r.error for r in runs if r.error)[:2000],
            "claims": _claims_for(res, rules, sc.snapshot),
            "recommendations": res.recommendations, "escalated": escalated,
            "verification": [v.to_dict() for v in res.verification], "conflicts": res.conflicts,
            "agent_runs": [{"agent": r.agent_name, "status": r.status.value, "latency_ms": r.latency_ms,
                            "llm_latency_ms": r.llm_latency_ms, "provider": r.provider, "model": r.model,
                            "llm_calls": r.llm_calls, "error": r.error, "raw_output": r.raw_output}
                           for r in res.agent_runs],
            "providers": sorted({r.provider for r in runs if r.provider}),
            "models": sorted({r.model for r in runs if r.model}),
            "fallback_used": method != "A_rules" and (any(r.provider == "rule_engine" for r in runs)
                                                      or any(f.produced_by.fallback_from for f in res.aggregated_findings)),
            "llm_calls": sum(r.llm_calls for r in runs), "llm_latency_ms": round(sum(llm_lat), 2) if llm_lat else None,
            "prompt_tokens": sum(pt) if pt else None, "completion_tokens": sum(ct) if ct else None,
            "notes": res.notes}


class Runner:
    def __init__(self, config: Dict[str, Any], log: Callable[[str], None] = print):
        self.cfg = {**DEFAULT_CONFIG, **config}
        self.log = log
        unknown = [m for m in self.cfg["methods"] if m not in METHODS]
        if unknown:
            raise ValueError(f"unknown/pending methods {unknown}; available: {list(METHODS)}; "
                             f"pending: {PENDING_METHODS}")
        self.rules = RuleSet()
        self.rec = RecommendationAgent()

    def _llm(self) -> ResilientLLM:
        c = self.cfg["llm"]
        return ResilientLLM(build_chain(list(c["chain"])), timeout_s=c["timeout_s"], max_retries=c["max_retries"],
                            backoff_base_s=c["backoff_base_s"], temperature=c["temperature"],
                            max_tokens=c["max_tokens"])

    def _method(self, name: str):
        oc = OrchestratorConfig(**self.cfg["orchestrator"])
        if name == "A_rules":
            eng = RuleEngine(self.rules)
            return lambda sc, rep: run_method_a(eng, sc.snapshot, sc.id, self.rec)
        llm = self._llm()
        if name == "B_single_llm":
            agent = make_single_llm(llm, fallback_to_rules=False)
            return lambda sc, rep: run_method_b(agent, sc.snapshot, sc.id, rep, self.rules, self.rec,
                                                self.cfg["orchestrator"]["agent_timeout_s"])
        hybrid = name == "ABL4_D_hybrid"
        agents = make_specialists(llm, name, fallback_to_rules=hybrid, rule_engine=RuleEngine(self.rules))
        if name == "C_multi_agent":
            verifier = None
        elif name == "ABL3_D_llm_verifier":
            verifier = self._llm_verifier = LLMVerifier(self._llm())
        else:
            verifier = DeterministicVerifier(self.rules)
        orch = Orchestrator(agents, oc, verifier, self.rec, self.rules, method=name)
        return lambda sc, rep: orch.run(sc.snapshot, sc.id, rep)

    def run(self) -> Dict[str, Any]:
        cfg = self.cfg
        random.seed(cfg["seed"])
        np.random.seed(cfg["seed"] % (2 ** 32))
        ds_path = REPO_ROOT / cfg["dataset"]
        sp_path = REPO_ROOT / cfg["splits"]
        records = load_jsonl(ds_path)
        splits = json.loads(sp_path.read_text())["assignments"]
        report, scenarios = validate_dataset(records, splits)
        if not report.ok:
            raise ValueError(f"dataset validation failed: {report.errors[:5]}")
        chosen = [s for s in scenarios if cfg["split"] == "all" or splits[s.id] == cfg["split"]]
        if not chosen:
            raise ValueError(f"no scenarios in split {cfg['split']}")

        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        exp_id = f"{cfg['experiment_name']}_{ts}_{uuid.uuid4().hex[:6]}"
        root = REPO_ROOT / cfg["output_root"]
        raw_dir = root / "raw" / exp_id
        raw_dir.mkdir(parents=True, exist_ok=False)  # never overwrite
        llm_methods = [m for m in cfg["methods"] if m != "A_rules"]
        manifest = {
            "experiment_id": exp_id, "started_at": datetime.now(timezone.utc).isoformat(),
            "runner_version": RUNNER_VERSION, "git_commit": _git("rev-parse", "HEAD"),
            "git_dirty": bool(_git("status", "--porcelain")), "git_branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
            "dataset": {"path": cfg["dataset"], "sha256": file_sha256(ds_path),
                        "version": sorted({r["dataset_version"] for r in records}), "n_total": len(records)},
            "splits": {"path": cfg["splits"], "sha256": file_sha256(sp_path), "split": cfg["split"],
                       "n_scenarios": len(chosen)},
            "seed": cfg["seed"], "methods": {m: METHODS[m] for m in cfg["methods"]},
            "llm_chain": cfg["llm"]["chain"] if llm_methods else [],
            "prompt_version": PROMPT_VERSION, "thresholds_version": self.rules.version,
            "devl_version": DEVL_VERSION, "llm_verifier_version": LLM_VERIFIER_VERSION,
            "verifier_prompt_version": VERIFIER_PROMPT_VERSION, "schema_version": SCHEMA_VERSION,
            "dependency_versions": _versions(),
            "environment": {"python": platform.python_version(), "platform": platform.platform(),
                            "machine": platform.machine(), "processor": platform.processor(),
                            "logical_cpus": psutil.cpu_count(), "ram_bytes": psutil.virtual_memory().total},
            "nondeterministic": any(n not in ("mock_normal", "mock_fail") for n in cfg["llm"]["chain"])
            and bool(llm_methods),
            "pipeline_test_only": any(n.startswith("mock") for n in cfg["llm"]["chain"]) and bool(llm_methods),
            "reproduce_command": f"python manage.py run_research_experiment --config <config.json from {exp_id}>",
        }
        (raw_dir / "config.json").write_text(json.dumps(cfg, indent=2))
        (raw_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))

        preds: List[Dict[str, Any]] = []
        with open(raw_dir / "predictions.jsonl", "w", encoding="utf-8") as out:
            for m in cfg["methods"]:
                fn = self._method(m)
                n_vcalls = 0
                self.log(f"[{exp_id}] method {m}: {len(chosen)} scenarios")
                for sc in chosen:
                    rep = sc.user_report if cfg["include_user_report"] else ""
                    tracemalloc.start()
                    c0, t0 = time.process_time(), time.perf_counter()
                    res, err = None, ""
                    try:
                        res = fn(sc, rep)
                    except Exception as exc:  # noqa: BLE001 - recorded as a failed prediction
                        err = f"{type(exc).__name__}: {exc}"[:2000]
                    wall, cpu = (time.perf_counter() - t0) * 1000, (time.process_time() - c0) * 1000
                    peak = tracemalloc.get_traced_memory()[1] / 1024
                    tracemalloc.stop()
                    p = _prediction(sc, m, res, wall, cpu, peak, self.rules, err)
                    if m == "ABL3_D_llm_verifier":
                        vc = self._llm_verifier.calls[n_vcalls:]
                        n_vcalls = len(self._llm_verifier.calls)
                        p["verifier_llm_calls"] = sum(c["attempts"] for c in vc)
                        p["llm_calls"] += p["verifier_llm_calls"]
                        p["llm_latency_ms"] = round((p.get("llm_latency_ms") or 0) + sum(c["latency_ms"] for c in vc), 2)
                        p["verifier_failures"] = sum("verifier_failure" in n for v in p.get("verification", [])
                                                     for n in v.get("notes", []))
                    preds.append(p)
                    out.write(json.dumps(p, ensure_ascii=False, default=str) + "\n")
                    out.flush()

        metrics = compute_all(preds)
        stats = compare_methods(preds, cfg["seed"], cfg["bootstrap_samples"]) if len(cfg["methods"]) > 1 else {}
        for sub, payload in (("metrics", {"experiment_id": exp_id, "definitions": METRIC_DEFINITIONS,
                                          "by_method": metrics}),
                             ("statistical_analysis", {"experiment_id": exp_id, **stats})):
            d = root / sub
            d.mkdir(parents=True, exist_ok=True)
            target = d / f"{exp_id}.json"
            if target.exists():
                raise FileExistsError(target)
            target.write_text(json.dumps(payload, indent=2, default=str))
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        (raw_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
        rd = root / "reports"
        rd.mkdir(parents=True, exist_ok=True)
        (rd / f"{exp_id}.md").write_text(summary_markdown(manifest, metrics, stats))
        self.log(f"[{exp_id}] done: {len(preds)} predictions")
        return {"experiment_id": exp_id, "manifest": manifest, "metrics": metrics, "stats": stats,
                "raw_dir": str(raw_dir)}


def _f(x) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def summary_markdown(man: Dict[str, Any], metrics: Dict[str, Any], stats: Dict[str, Any]) -> str:
    L = [f"# Experiment {man['experiment_id']}", ""]
    if man.get("pipeline_test_only"):
        L += ["> **PIPELINE TEST ONLY.** Mock LLM providers were used. These numbers say nothing about "
              "diagnostic performance and must not be reported.", ""]
    L += [f"- Commit: `{man['git_commit']}`{' (dirty)' if man['git_dirty'] else ''}",
          f"- Dataset: `{man['dataset']['path']}` v{man['dataset']['version']} sha256 `{man['dataset']['sha256'][:12]}`",
          f"- Split: {man['splits']['split']} (n={man['splits']['n_scenarios']})", f"- Seed: {man['seed']}",
          f"- LLM chain: {man['llm_chain']}; nondeterministic: {man['nondeterministic']}", "",
          "| Method | n | Accuracy | Macro F1 | Coverage | Grounding | Unsupported out | Unsup. rejected | "
          "False rej. | Escalation | Unnecessary repl. | Median ms | P95 ms | Success |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m, r in metrics.items():
        c, e, rc, p = r["classification"], r["evidence"], r["recommendation"], r["performance"]
        L.append(f"| {m} | {c['n']} | {_f(c['accuracy'])} | {_f(c['macro_f1'])} | {_f(c['coverage'])} | "
                 f"{_f(e['evidence_grounding_rate'])} | {_f(e['unsupported_output_rate'])} | "
                 f"{_f(e['unsupported_claim_rejection_rate'])} | {_f(e['false_rejection_rate'])} | "
                 f"{_f(e['human_escalation_rate'])} | {_f(rc['unnecessary_replacement_rate'])} | "
                 f"{_f(p['latency_ms']['median'])} | {_f(p['latency_ms']['p95'])} | {_f(p['success_rate'])} |")
    if stats.get("pairwise"):
        L += ["", "## Paired comparisons (unadjusted)", "", "| Pair | n | McNemar p | discordant | exploratory |",
              "|---|---|---|---|---|"]
        for k, v in stats["pairwise"].items():
            L.append(f"| {k} | {v['n_paired']} | {_f(v['mcnemar']['p_value'])} | {v['mcnemar']['discordant']} | "
                     f"{v['exploratory']} |")
    L += ["", "Metric definitions: see the metrics JSON (`definitions`)."]
    return "\n".join(L) + "\n"
