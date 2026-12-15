"""Două analize suplimentare:

1. Sensibilitatea la presupuneri: ponderea aglomerării w_crowd (cât costă un pasager peste
   capacitate, în minute de așteptare) și limita pe linie max_factor (de câte ori pot crește
   cursele față de S0). Varianta optim_exact (același optim pe care îl atinge algoritmul
   genetic, dar mult mai rapid), 10 seed-uri, scenariile s0_normal și cerere_zona_20.
2. Algoritmul genetic față de optimul exact, pe 300 de probleme de alocare (un mod, o fereastră,
   cerere Poisson, alocarea curentă perturbată): diferența de cost și timpul de calcul.

    python scripts/sensitivity.py           # ~3 min
    python scripts/sensitivity.py --plot-only   # doar figura, din CSV
Rezultate: results/sensitivity/*.csv, figurile results/figures/sensitivity și ga_vs_exact.
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sada.config import load_config
from sada.p4.experiments import context, simulate
from sada.p4.ga_alloc import UNIT, Problem, exact, genetic
from sada.plotting import savefig, setup_style

W_CROWD = [0, 5, 15, 45, 135]
MAX_FACTOR = [1.5, 2.0, 3.0, 5.0]


def sweep(cfg0, seeds):
    rows = []
    for scen in ["s0_normal", "cerere_zona_20"]:
        for wc in W_CROWD:
            for mf in MAX_FACTOR:
                cfg = copy.deepcopy(cfg0)
                cfg["allocation"].update(w_crowd=wc, max_factor=mf)
                for seed in seeds:
                    m, _ = simulate(cfg, cfg["scenarios"][scen], cfg["variants"]["optim_exact"],
                                    np.random.default_rng(seed), seed)
                    rows.append({"scenario": scen, "w_crowd": wc, "max_factor": mf, "seed": seed, **m})
        print(f"  {scen}: gata")
    return pd.DataFrame(rows)


def ga_vs_exact(cfg, n=300, seed=7):
    base, _, _ = context(cfg)
    rng = np.random.default_rng(seed)
    p = {"cv": cfg["allocation"]["load_cv"], "w_crowd": cfg["allocation"]["w_crowd"], "window_min": 15}
    ga = cfg["ga"]
    rows, curves = [], []
    modes = sorted(set(base.mode.values()))
    for k in range(n):
        m = modes[k % len(modes)]
        R = [r for r in base.routes if base.mode[r] == m]
        w = int(rng.integers(0, 8))
        f = rng.uniform(0.8, 1.3)
        D = np.array([rng.poisson(base.demand[(r, w)] * f) for r in R], float)
        x0 = np.array([round(base.trips[r] * UNIT) for r in R])
        lo = np.minimum(x0, 12)
        hi = np.floor(cfg["allocation"]["max_factor"] * x0).astype(int)
        prob = Problem(D, [base.capacity[r] for r in R], [base.vh_per_trip[r] for r in R], lo, hi,
                       base.budget_mode[m], p)
        cur = np.clip(x0 + rng.integers(-3, 4, len(R)), lo, hi)
        t0 = time.perf_counter()
        xg, cg, hist = genetic(prob, rng, pop=ga["pop"], gens=ga["gens"], tour=ga["tournament"], p_mut=ga["p_mut"],
                               seeds=[cur, x0])
        tg = time.perf_counter() - t0
        t0 = time.perf_counter()
        xe, ce = exact(prob)
        te = time.perf_counter() - t0
        rows.append({"mode": m, "lines": len(R), "gap_pct": 100 * (cg - ce) / ce, "optimal": bool(cg <= ce + 1e-6),
                     "ga_ms": 1000 * tg, "exact_ms": 1000 * te, "s0_gap_pct": 100 * (prob.cost(prob.repair(x0))[0] - ce) / ce})
        curves.append([100 * (h - ce) / ce for h in hist])
    return pd.DataFrame(rows), np.array(curves)


def plot_sweep(cfg, summ):
    fix = {}
    for scen in ["s0_normal", "cerere_zona_20"]:
        rows = [simulate(cfg, cfg["scenarios"][scen], cfg["variants"]["orar_fix"], np.random.default_rng(sd), sd)[0]
                for sd in range(cfg["experiment"]["base_seed"], cfg["experiment"]["base_seed"] + 10)]
        fix[scen] = pd.DataFrame(rows).mean()
    titles = {"s0_normal": "zi normală", "cerere_zona_20": "+20% cerere, Complexul Studențesc"}
    fig, axes = plt.subplots(2, 2, figsize=(10, 5.6), sharex=True)
    for j, scen in enumerate(["s0_normal", "cerere_zona_20"]):
        g = summ[summ.scenario == scen]
        for i, (k, lab) in enumerate([("crowded_pax_pct", "Pasageri peste capacitate [%]"),
                                      ("mean_wait_min", "Așteptare medie [min]")]):
            ax = axes[i, j]
            for c, mf in enumerate(MAX_FACTOR):
                h = g[g.max_factor == mf].sort_values("w_crowd")
                ax.plot(range(len(W_CROWD)), h[k], "x--" if mf == MAX_FACTOR[-1] else "o-", color=f"C{c}",
                        label=f"cel mult {mf:g}× cursele S0" + (" (= 3×: limita nu mai e atinsă)" if mf == 5.0 else ""))
            ax.axhline(fix[scen][k], color="k", ls=":", lw=1)
            ax.text(len(W_CROWD) - 1, fix[scen][k], "orarul S0", ha="right", va="bottom", fontsize=8)
            if j == 0:
                ax.set_ylabel(lab)
            if i == 0:
                ax.set_title(titles[scen], fontsize=10)
            if i == 1:
                ax.set_xticks(range(len(W_CROWD)), [str(w) for w in W_CROWD])
                ax.set_xlabel("w_crowd: costul unui pasager peste capacitate [min de așteptare]")
    axes[0, 0].legend(fontsize=7)
    fig.suptitle("Sensibilitatea: ponderea aglomerării și limita pe linie (optimul exact, 10 seed-uri)", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    savefig(fig, "results/figures/sensitivity")


def main():
    cfg = load_config("config/default.yaml")
    if "--plot-only" in __import__("sys").argv:
        setup_style()
        df = pd.read_csv("results/sensitivity/sensitivity.csv")
        summ = df.groupby(["scenario", "w_crowd", "max_factor"])[
            ["mean_wait_min", "crowded_pax_pct", "overcrowded_trip_pct", "coverage_pct"]].mean().reset_index()
        return plot_sweep(cfg, summ)
    out = Path("results/sensitivity")
    out.mkdir(parents=True, exist_ok=True)
    setup_style()

    print("1. Sensibilitatea (w_crowd × max_factor)")
    df = sweep(cfg, [cfg["experiment"]["base_seed"] + i for i in range(10)])
    df.to_csv(out / "sensitivity.csv", index=False)
    summ = df.groupby(["scenario", "w_crowd", "max_factor"])[
        ["mean_wait_min", "crowded_pax_pct", "overcrowded_trip_pct", "coverage_pct"]].mean().reset_index()
    (out / "summary.json").write_text(summ.to_json(orient="records", force_ascii=False), encoding="utf-8")
    plot_sweep(cfg, summ)

    print("2. Algoritmul genetic vs. optimul exact")
    gv, curves = ga_vs_exact(cfg)
    gv.to_csv(out / "ga_vs_exact.csv", index=False)
    info = {"probleme": len(gv), "ga_optim_pct": 100 * gv.optimal.mean(), "gap_mediu_pct": gv.gap_pct.mean(),
            "gap_max_pct": gv.gap_pct.max(), "ga_ms_median": gv.ga_ms.median(), "exact_ms_median": gv.exact_ms.median(),
            "s0_peste_optim_median_pct": gv.s0_gap_pct.median()}
    (out / "ga_vs_exact.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print("  ", {k: round(v, 3) if isinstance(v, float) else v for k, v in info.items()})
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    med = np.median(curves, 0)
    axes[0].plot(med, color="C0", label="mediana")
    axes[0].fill_between(range(curves.shape[1]), np.percentile(curves, 10, 0), np.percentile(curves, 90, 0),
                         color="C0", alpha=0.2, label="percentilele 10–90")
    axes[0].set_yscale("symlog", linthresh=0.01)
    axes[0].set_xlabel("Generație")
    axes[0].set_ylabel("Costul celui mai bun individ\npeste optim [%]")
    axes[0].legend(fontsize=8)
    axes[0].set_title(f"Convergența ({len(gv)} probleme)", fontsize=10)
    for k, mo in enumerate(sorted(gv["mode"].unique())):
        g = gv[gv["mode"] == mo]
        axes[1].scatter(g.exact_ms, g.ga_ms, s=10, alpha=0.6, color=f"C{k}", label=f"{mo} ({g.lines.iloc[0]} linii)")
    lim = [0, max(gv.ga_ms.max(), gv.exact_ms.max()) * 1.05]
    axes[1].plot(lim, lim, color="0.6", ls=":")
    axes[1].set_xlabel("Optim exact (MILP) [ms]")
    axes[1].set_ylabel("Algoritm genetic [ms]")
    axes[1].set_title("Timpul de calcul pe decizie", fontsize=10)
    axes[1].legend(fontsize=8)
    savefig(fig, "results/figures/ga_vs_exact")
    print("Salvat results/sensitivity/ și figurile.")


if __name__ == "__main__":
    main()
