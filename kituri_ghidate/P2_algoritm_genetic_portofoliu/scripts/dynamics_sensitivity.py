"""Cât contează răspunsul la schimbare când schimbările sunt DESE? (v2)

Pe tm_A_40, problema se schimbă la fiecare τ generații (τ ∈ {5, 10, 25, 50}), aleator dar
la fel pentru toate variantele cu același seed: cu probabilitatea 1/2 bugetul devine
U(0,6; 1,4) × bugetul inițial, altfel ponderea echității devine U(0; 0,6). Optimul exact al
fiecărei stări se calculează cu MILP. Metrica: eroarea offline (Branke, 2002).

    python scripts/dynamics_sensitivity.py           # ~6 min
    python scripts/dynamics_sensitivity.py --plot-only

Rezultate: results/dynamics/dynamics.csv, summary.json, figura results/figures/dynamics.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sada.config import load_config
from sada.p2.controller import DynamicGAController
from sada.p2.dynamic import ChangeSchedule
from sada.p2.exact import solve
from sada.p2.ga import DynamicGA
from sada.p2.problem import Problem
from sada.plotting import savefig, setup_style

TAUS = [5, 10, 25, 50]
VARIANTS = {"ag_static": ("none", "repair"), "ag_hipermut": ("hypermutation", "repair"),
            "ag_imigranti": ("immigrants", "repair"), "ag_repornire": ("restart", "repair"),
            "ag_arhiva": ("archive", "repair"), "ag_static_pen": ("none", "penalty"),
            "ag_penalizare": ("hypermutation", "penalty")}
LABEL = {"ag_static": "static (reparare)", "ag_hipermut": "hipermutație", "ag_imigranti": "imigranți",
         "ag_repornire": "repornire parțială", "ag_arhiva": "arhivă", "ag_static_pen": "static (penalizare)",
         "ag_penalizare": "hipermutație (penalizare)"}


def random_schedule(base: Problem, tau: int, n_gen: int, rng):
    """Schimbările aleatoare și optimul exact al fiecărei stări."""
    p = base.copy()
    changes, optima = [], [solve(p)[1]]
    for g in range(tau, n_gen, tau):
        if rng.random() < 0.5:
            target = base.budget * rng.uniform(0.6, 1.4)
            c = {"generation": g, "type": "budget_scale", "factor": target / p.budget}
        else:
            we = float(rng.uniform(0.0, 0.6))
            c = {"generation": g, "type": "weights", "w_benefit": 1 - we, "w_equity": we}
        p.apply_change(c)
        changes.append(c)
        optima.append(solve(p)[1])
    return changes, optima


def offline_error(history, changes, optima):
    starts = [0] + [c["generation"] for c in changes]
    err = []
    for h in history:
        k = np.searchsorted(starts, h["generation"], side="right") - 1
        opt = optima[k]
        val = h["best_objective"] if h["best_feasible"] else 0.0
        err.append(max(0.0, (opt - val) / opt))
    return 100 * float(np.mean(err))


def run(cfg, seeds, n_gen=400):
    base = Problem.from_json(cfg["scenarios"]["tm_A_40"]["instance"])
    rows = []
    for tau in TAUS:
        for seed in seeds:
            changes, optima = random_schedule(base, tau, n_gen, np.random.default_rng(10_000 + seed))
            for vn, (resp, cons) in VARIANTS.items():
                p = base.copy()
                ga = DynamicGA(p, {**cfg["ga"], "constraint": cons}, np.random.default_rng(seed))
                ctrl = None if resp == "none" else DynamicGAController({**cfg["controller"], "response": resp})
                h = ga.run(n_gen, ChangeSchedule(changes), ctrl)
                rows.append({"tau": tau, "seed": seed, "variant": vn, "offline_error": offline_error(h, changes, optima),
                             "evaluations": ga.evaluations,
                             "detected_pct": 100 * len(ctrl.k.state["detections"]) / len(changes) if ctrl else np.nan})
        print(f"  τ = {tau}: gata")
    return pd.DataFrame(rows)


def plot(df):
    setup_style()
    summ = df.groupby(["tau", "variant"]).offline_error.agg(["mean", "std", "count"]).reset_index()
    fig, ax = plt.subplots(figsize=(8, 4))
    for k, vn in enumerate(VARIANTS):
        g = summ[summ.variant == vn].sort_values("tau")
        ax.errorbar(g.tau, g["mean"], yerr=1.96 * g["std"] / np.sqrt(g["count"]), fmt="o-" if "pen" not in vn else "s--",
                    color=f"C{k}", capsize=2, label=LABEL[vn])
    ax.set_xscale("log")
    ax.set_xticks(TAUS, [str(t) for t in TAUS])
    ax.set_yscale("log")
    from matplotlib.ticker import FuncFormatter, NullFormatter
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_yticks([0.5, 1, 2, 5])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",")))
    ax.set_xlabel("τ: generații între două schimbări")
    ax.set_ylabel("Eroarea offline [%] (scară log)")
    ax.set_title("Cât contează răspunsul când problema se schimbă des (tm_A_40, IC 95%)", fontsize=10)
    ax.legend(fontsize=7, ncol=2)
    savefig(fig, "results/figures/dynamics")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--plot-only", action="store_true")
    a = ap.parse_args()
    out = Path("results/dynamics")
    if a.plot_only:
        return plot(pd.read_csv(out / "dynamics.csv"))
    cfg = load_config("config/default.yaml")
    df = run(cfg, list(range(cfg["experiment"]["base_seed"], cfg["experiment"]["base_seed"] + a.seeds)))
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "dynamics.csv", index=False)
    summ = df.groupby(["tau", "variant"])[["offline_error", "detected_pct"]].mean().reset_index()
    (out / "summary.json").write_text(summ.to_json(orient="records"), encoding="utf-8")
    print(summ.pivot(index="variant", columns="tau", values="offline_error").round(2).to_string())
    plot(df)


if __name__ == "__main__":
    main()
