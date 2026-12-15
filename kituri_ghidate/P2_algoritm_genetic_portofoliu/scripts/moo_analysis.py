"""Varianta cu două obiective (GHID.md, pasul 8): NSGA-II pe 30 de seed-uri, hipervolumul față
de frontul Pareto EXACT, și locul soluțiilor cu o singură funcție obiectiv ponderată pe front.

    python scripts/moo_analysis.py            # ~2 min

Frontul exact: enumerare pentru n = 20; pentru n = 40, metoda ε-constrângerii iterative cu MILP
(max beneficiu cu echitate ≥ ε; ε crește la fiecare pas peste echitatea punctului găsit).
Punctul de referință al hipervolumului e fix, [0, 0] (beneficiu și echitate nule), pentru
toate rulările.
Rezultate: results/moo/*.csv, summary.json; figura results/figures/pareto.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sada.config import load_config
from sada.p2.exact import solve
from sada.p2.moo import _nondominated, exact_front, hypervolume, run_nsga2
from sada.p2.problem import Problem
from sada.plotting import savefig, setup_style

REF = [0.0, 0.0]


def eps_front(problem: Problem, n_eps: int = 80) -> np.ndarray:
    """Frontul exact prin ε-constrângere: max beneficiu cu echitate ≥ ε (MILP cu liniarizarea
    redundanțelor). ε parcurge [0, echitatea maximă]."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    n = problem.n
    R_b = problem.red_b if problem.has_interactions else np.zeros((n, n))
    R_e = problem.red_e if problem.has_interactions else np.zeros((n, n))
    pairs = [(i, j) for i in range(n) for j in range(i + 1, n) if R_b[i, j] > 0 or R_e[i, j] > 0]
    m = len(pairs)

    def solve_max(cb, ce, eps=None):
        # obiectiv: max cb·(b x − Σ rb y) + ce·(e x − Σ re y)
        c = -np.concatenate([cb * problem.benefit + ce * problem.equity,
                             [-(cb * R_b[i, j] + ce * R_e[i, j]) for i, j in pairs]])
        A, lb, ub = [np.concatenate([problem.cost, np.zeros(m)])[None]], [-np.inf], [problem.budget + 1e-9]
        for k, (i, j) in enumerate(pairs):
            row = np.zeros(n + m)
            row[i], row[j], row[n + k] = 1, 1, -1
            A.append(row[None])
            lb.append(-np.inf)
            ub.append(1)
        if eps is not None:
            A.append(np.concatenate([problem.equity, [-R_e[i, j] for i, j in pairs]])[None])
            lb.append(eps)
            ub.append(np.inf)
        res = milp(c, constraints=LinearConstraint(np.vstack(A), lb, ub), integrality=np.ones(n + m),
                   bounds=Bounds(np.zeros(n + m), np.concatenate([problem.available.astype(float), np.ones(m)])),
                   options={"mip_rel_gap": 0.0})
        if not res.success:
            return None
        return np.round(res.x[:n]).astype(int)
    # ε-constrângere iterativă (completă): după fiecare punct găsit, ε urcă imediat peste echitatea
    # lui, deci următorul punct nedominat nu poate fi sărit (o grilă fixă de ε poate sări puncte)
    pts, eps = [], 0.0
    for _ in range(n_eps * 5):
        x = solve_max(1.0, 1e-4, eps)
        if x is None:
            break
        b, e = problem.objectives(x)
        pts.append((b, e))
        eps = e + 1e-3
    return _nondominated(np.array(pts))


def weighted_points(problem: Problem, ws=np.linspace(0, 1, 11)):
    """Optimul cu o singură funcție obiectiv ponderată, pentru mai multe ponderi."""
    out = []
    for w in ws:
        q = problem.copy()
        q.w_benefit, q.w_equity = 1 - w, w
        x, _ = solve(q)
        out.append((w, *problem.objectives(x)))
    return np.array(out)


def main():
    cfg = load_config("config/default.yaml")
    out = Path("results/moo")
    out.mkdir(parents=True, exist_ok=True)
    setup_style()
    summary, rows = {}, []
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, name in zip(axes, ["tm_A_20", "tm_A_40"]):
        p = Problem.from_json(cfg["scenarios"][name]["instance"])
        front = exact_front(p) if p.n <= 20 else eps_front(p)
        hv_true = hypervolume(-front, REF)
        hvs, fronts = [], []
        for seed in range(30):
            res = run_nsga2(p, pop_size=100, n_gen=200, seed=1000 + seed)
            F = -np.atleast_2d(res.F)
            hvs.append(hypervolume(-F, REF))
            fronts.append(F)
            rows.append({"instance": name, "seed": 1000 + seed, "hv": hvs[-1], "hv_ratio": hvs[-1] / hv_true,
                         "n_points": len(F)})
        wp = weighted_points(p)
        summary[name] = {"n_front_exact": int(len(front)), "hv_exact": hv_true, "hv_mean": float(np.mean(hvs)),
                         "hv_std": float(np.std(hvs, ddof=1)), "hv_ratio_mean": float(np.mean(hvs) / hv_true),
                         "hv_ratio_min": float(np.min(hvs) / hv_true),
                         "weighted_on_front": int(len(np.unique(wp[:, 1:], axis=0))),
                         "front": front.tolist(), "weighted": wp.tolist(),
                         "nsga_example": fronts[int(np.argsort(hvs)[len(hvs) // 2])].tolist()}
        ax.plot(front[:, 0], front[:, 1], "o-", color="k", ms=3, lw=1, label=f"frontul exact ({len(front)} puncte)")
        med = fronts[int(np.argsort(hvs)[len(hvs) // 2])]
        ax.scatter(med[:, 0], med[:, 1], s=26, color="C0", alpha=0.8, label="NSGA-II (rularea mediană)", zorder=3)
        ax.scatter(wp[:, 1], wp[:, 2], marker="*", s=110, color="C3", zorder=4,
                   label="optimul ponderat (w_echitate = 0 … 1)")
        for w, b, e in wp[::2]:
            ax.annotate(f"{w:.1f}", (b, e), xytext=(4, 4), textcoords="offset points", fontsize=7, color="C3")
        ax.set_title(f"{name}: HV(NSGA-II) = {np.mean(hvs) / hv_true:.1%} din HV exact (30 de seed-uri)", fontsize=9)
        ax.set_xlabel("Beneficiu [mii ore-persoană/an, model]")
        ax.set_ylabel("Echitate [model]")
        ax.legend(fontsize=7)
        print(f"{name}: front exact {len(front)} puncte; HV NSGA-II = {np.mean(hvs) / hv_true:.2%} ± "
              f"{np.std(hvs, ddof=1) / hv_true:.2%} din exact; optimul ponderat dă "
              f"{summary[name]['weighted_on_front']} puncte distincte")
    savefig(fig, "results/figures/pareto")
    pd.DataFrame(rows).to_csv(out / "nsga2_runs.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
