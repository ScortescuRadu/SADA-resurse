"""Sensibilitatea nivelului 3 la cele două presupuneri: bugetul de recalculări pe ciclu
și capacitatea străzilor (perechi deviate pe bandă). Varianta nivele_1_3.

    python scripts/sensitivity.py            # ~3 min
    python scripts/sensitivity.py --seeds 3  # test rapid

Rezultate: results/sensitivity/sensitivity.csv, summary.json, figura results/figures/sensitivity.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sada.config import load_config
from sada.p3.experiments import simulate
from sada.plotting import savefig, setup_style

BUDGETS = [5, 10, 30, 100, 1000]
CAPS = [5, 10, 20, None]          # None = fără limită


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--plot-only", action="store_true", help="doar figura, din results/sensitivity/sensitivity.csv")
    a = ap.parse_args()
    if a.plot_only:
        df = pd.read_csv("results/sensitivity/sensitivity.csv")
        df["capacity"] = df["capacity"].astype(str)
        return plot(df)
    cfg0 = load_config("config/default.yaml")
    seeds = [cfg0["experiment"]["base_seed"] + i for i in range(a.seeds)]
    rows = []
    for scen in ["aleator", "inundatie", "rauri"]:
        sd = seeds if cfg0["scenarios"][scen]["failure"] == "random" else seeds[:1]
        for b in BUDGETS:
            for c in CAPS:
                cfg = copy.deepcopy(cfg0)
                cfg["recovery"].update(level3_budget=b, edge_capacity=c)
                for seed in sd:
                    m, _ = simulate(cfg, cfg["scenarios"][scen], cfg["variants"]["nivele_1_3"],
                                    np.random.default_rng(seed), seed)
                    rows.append({"scenario": scen, "budget": b, "capacity": "∞" if c is None else c, "seed": seed, **m})
        print(f"{scen}: gata")
    df = pd.DataFrame(rows)
    df["capacity"] = df["capacity"].astype(str)
    out = Path("results/sensitivity")
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "sensitivity.csv", index=False)
    keys = ["od_connected_pct", "recovery_steps", "ctrl_time_ms", "max_load_per_lane", "cost_increase_pct"]
    summ = df.groupby(["scenario", "budget", "capacity"], sort=False)[keys].mean().reset_index()
    (out / "summary.json").write_text(summ.to_json(orient="records", force_ascii=False), encoding="utf-8")
    plot(df)
    print(summ.round(1).to_string(index=False))


def plot(df):
    keys = ["od_connected_pct", "recovery_steps"]
    summ = df.groupby(["scenario", "budget", "capacity"], sort=False)[keys].mean().reset_index()
    setup_style()
    capl = ["5", "10", "20", "∞"]
    fig, axes = plt.subplots(2, 3, figsize=(12, 6.2))
    for j, scen in enumerate(["aleator", "inundatie", "rauri"]):
        g = summ[summ.scenario == scen]
        for i, (k, lab, cmap) in enumerate([("od_connected_pct", "Perechi servite [%]", "viridis"),
                                            ("recovery_steps", "Timp de recuperare [cicluri]", "magma_r")]):
            M = np.array([[g[(g.budget == b) & (g.capacity.astype(str) == c)][k].iloc[0] for c in capl] for b in BUDGETS])
            ax = axes[i, j]
            im = ax.imshow(M, cmap=cmap, aspect="auto")
            for (r, c), v in np.ndenumerate(M):
                rgb = im.cmap(im.norm(v))[:3]
                lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
                ax.text(c, r, f"{v:.1f}", ha="center", va="center", fontsize=8, color="w" if lum < 0.5 else "k")
            ax.set_xticks(range(len(capl)), capl)
            ax.set_yticks(range(len(BUDGETS)), BUDGETS)
            ax.grid(False)
            if i == 0:
                ax.set_title({"aleator": "aleator 10%", "inundatie": "inundație (Bega, aval)", "rauri": "poduri centrale închise"}[scen], fontsize=10)
            if j == 0:
                ax.set_ylabel(f"{lab}\nbuget pe ciclu")
            if i == 1:
                ax.set_xlabel("capacitate [perechi deviate / bandă]")
    fig.suptitle("Sensibilitatea nivelului 3 (nivelurile 1–3): buget de recalculări × capacitatea străzilor", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    savefig(fig, "results/figures/sensitivity")


if __name__ == "__main__":
    main()
