"""Bucla Langton și bucla Byl (GHID.md, pasul 7): verificarea regulii față de Golly,
replicările, perturbările. Rezultatele ajung în results/ca/ și results/figures/.

    python scripts/loops_analysis.py              # ~4 min pe 8 nuclee
    python scripts/loops_analysis.py --quick      # puține perturbări, pentru test

Perturbarea: la pasul t0, o celulă nenulă din bucla-mamă (sau din brațul ei) primește
starea 0 (celulă ștearsă) sau o altă stare nenulă, aleasă cu un seed fix. Rularea continuă
până la T și se compară cu rularea neperturbată: câte bucle noi au apărut, câte structuri
și celule are colonia, dacă grila a revenit identic.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sada.p3.ca import RuleTable, TableCA, read_rle
from sada.p3.loops import classify, perturb_run, replication_events, run_colony, verify_against_tree
from sada.plotting import savefig, setup_style

LOOPS = {
    # perioada din literatură: Langton (1984) 151 de pași; Byl (1989) ~25 de pași
    "langton": {"rule": "data/ca/Langtons-Loops.rule", "pattern": "data/ca/Langtons-Loops.rle",
                "size": 200, "steps": 620, "min_cells": 40, "t0": [0, 50, 100, 140], "literature": 151,
                "snapshots": [0, 151, 302, 453, 604]},
    "byl": {"rule": "data/ca/Byl-Loop.rule", "pattern": "data/ca/Byl-Loop.rle",
            "size": 100, "steps": 105, "min_cells": 6, "t0": [0, 8, 16, 22], "literature": 25,
            "snapshots": [0, 25, 50, 75, 100]},
}
OUTCOMES = ["refăcută complet", "replicare completă (colonie modificată)", "replicare parțială",
            "creștere haotică (fără copii)", "replicare oprită", "dispariție"]
COLORS = {"refăcută complet": "#2a9d8f", "replicare completă (colonie modificată)": "#8ab17d",
          "replicare parțială": "#e9c46a", "creștere haotică (fără copii)": "#b5838d",
          "replicare oprită": "#f4a261", "dispariție": "#e76f51"}
CMAP = ["#ffffff", "#1f4e9c", "#d62828", "#2a9d8f", "#f4c430", "#9b5de5", "#6c757d", "#00b4d8"]


def _clean(ax):
    ax.set_xticks([]), ax.set_yticks([])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)


def _job(args):
    name, t0, cell, new_state, ref_final = args
    L = LOOPS[name]
    r = perturb_run(L["rule"], L["pattern"], L["size"], L["steps"], t0, cell, new_state, L["min_cells"], ref_final)
    return {"loop": name, "t0": t0, "row": cell[0], "col": cell[1], "new_state": new_state, **r}


def mother_cells(name, t0):
    """Celulele nenule ale buclei-mamă la pasul t0 (dreptunghiul inițial, lărgit cu 3 celule
    ca să prindă brațul care crește)."""
    L = LOOPS[name]
    ca = TableCA(RuleTable.from_file(L["rule"]))
    pat = read_rle(L["pattern"])
    grid = ca.place(pat, shape=(L["size"], L["size"]))
    old = grid.copy()
    for _ in range(t0):
        grid = ca.step(grid)
    r0 = (L["size"] - pat.shape[0]) // 2
    c0 = (L["size"] - pat.shape[1]) // 2
    box = (slice(r0 - 3, r0 + pat.shape[0] + 3), slice(c0 - 3, c0 + pat.shape[1] + 3))
    cells = [(int(i) + box[0].start, int(j) + box[1].start) for i, j in np.argwhere(grid[box] > 0)]
    return cells, grid, old, (r0, c0), ca.rule.n_states


def snapshots_figure(name, res, path):
    L = LOOPS[name]
    snaps = res["snapshots"]
    fig, axes = plt.subplots(1, len(snaps), figsize=(2.5 * len(snaps), 2.7))
    for ax, (t, g) in zip(axes, sorted(snaps.items())):
        nz = np.argwhere(g > 0)
        if len(nz):
            (a, b), (c, d) = nz.min(0), nz.max(0)
            pad = 4
            g = g[max(0, a - pad):c + pad + 1, max(0, b - pad):d + pad + 1]
        from matplotlib.colors import ListedColormap
        ax.imshow(g, cmap=ListedColormap(CMAP[: max(8, int(g.max()) + 1)]), vmin=0, vmax=7, interpolation="nearest")
        n = next((r["distinct"] for r in res["series"] if r["t"] == t), 1)
        ax.set_title(f"t = {t}\n{n} {'buclă' if n == 1 else 'bucle'}", fontsize=9)
        _clean(ax)
    fig.suptitle(f"Bucla {name.capitalize()}: replicările (perioada {L['literature']} de pași în literatură)", fontsize=10)
    savefig(fig, path)


def growth_figure(series, path):
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.3))
    for ax, (name, df) in zip(axes, series.items()):
        L = LOOPS[name]
        ax.step(df["t"], df["distinct"], where="post", label="bucle distincte (copii exacte)", color="C0")
        ax.plot(df["t"], df["structures"], lw=0.8, color="C1", alpha=0.8, label=f"structuri ≥ {L['min_cells']} celule")
        for k in range(1, df["t"].max() // L["literature"] + 1):
            ax.axvline(k * L["literature"], color="0.7", lw=0.6, ls=":")
        ax.set_yscale("log", base=2)
        ax.set_xlabel("Pas")
        ax.set_title(f"{name.capitalize()} (linii: multipli de {L['literature']})", fontsize=10)
    axes[0].set_ylabel("Număr (scară log₂)")
    axes[0].legend(fontsize=8)
    savefig(fig, path)


def outcomes_figure(pert, path):
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.4), sharey=True)
    for ax, name in zip(axes, ["langton", "byl"]):
        d = pert[pert.loop == name]
        tab = pd.crosstab([d.t0, d.kind], d.outcome, normalize="index").reindex(columns=OUTCOMES, fill_value=0) * 100
        labels = [f"t0={a}\n{'șters' if b == 'stergere' else 'alta'}" for a, b in tab.index]
        bottom = np.zeros(len(tab))
        for o in OUTCOMES:
            ax.bar(range(len(tab)), tab[o], bottom=bottom, color=COLORS[o], label=o, width=0.8)
            bottom += tab[o].to_numpy()
        ax.set_xticks(range(len(tab)), labels, fontsize=7)
        ax.set_title(f"{name.capitalize()}: {len(d)} perturbări", fontsize=10)
    axes[0].set_ylabel("Perturbări [%]")
    fig.text(0.01, 0.01, "șters = celula primește starea 0; alta = altă stare nenulă", fontsize=7, color="0.4")
    axes[1].legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    savefig(fig, path)


def outcome_map(pert, name, path):
    """Bucla la t0 = 0, fiecare celulă colorată după rezultatul ștergerii ei."""
    L = LOOPS[name]
    cells, grid, _, (r0, c0), _ = mother_cells(name, 0)
    d = pert[(pert.loop == name) & (pert.t0 == 0) & (pert.kind == "stergere")]
    pat = read_rle(L["pattern"])
    fig, axes = plt.subplots(1, 2, figsize=(7.5, 3.3))
    from matplotlib.colors import ListedColormap
    axes[0].imshow(pat, cmap=ListedColormap(CMAP), vmin=0, vmax=7, interpolation="nearest")
    for (i, j), v in np.ndenumerate(pat):
        if v:
            axes[0].text(j, i, str(v), ha="center", va="center", fontsize=6, color="white" if v in (1, 2, 5) else "black")
    axes[0].set_title("Configurația inițială (stări)", fontsize=9)
    img = np.ones(pat.shape + (3,))
    for r in d.itertuples():
        i, j = r.row - r0, r.col - c0
        if 0 <= i < pat.shape[0] and 0 <= j < pat.shape[1]:
            h = COLORS[r.outcome].lstrip("#")
            img[i, j] = [int(h[k:k + 2], 16) / 255 for k in (0, 2, 4)]
    axes[1].imshow(img, interpolation="nearest")
    axes[1].set_title("Rezultatul ștergerii fiecărei celule (t0 = 0)", fontsize=9)
    for ax in axes:
        _clean(ax)
    for o in OUTCOMES:
        axes[1].plot([], [], "s", color=COLORS[o], label=o)
    axes[1].legend(fontsize=6, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    savefig(fig, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    out = Path("results/ca")
    out.mkdir(parents=True, exist_ok=True)
    setup_style()

    summary, series = {}, {}
    for name, L in LOOPS.items():
        ver = verify_against_tree(L["rule"])
        res = run_colony(L["rule"], L["pattern"], L["size"] + (100 if name == "langton" else 0),
                         L["steps"] if name == "byl" else 760, min_cells=L["min_cells"], snapshots=L["snapshots"])
        df = pd.DataFrame(res["series"])
        df.to_csv(out / f"{name}_series.csv", index=False)
        series[name] = df
        ev = replication_events(res["series"])
        summary[name] = {"verificare_golly": ver, "perioada_masurata": ev[0] if ev else None,
                         "perioada_literatura": L["literature"], "replicari": ev,
                         "bucle_la_final": int(df["distinct"].iloc[-1]), "pasi": int(df["t"].iloc[-1])}
        print(f"{name}: tabel = arbore Golly pe {ver['neighbourhoods']} vecinătăți: {ver['identical']}; "
              f"prima replicare la t = {summary[name]['perioada_masurata']} (literatura: {L['literature']}); "
              f"{summary[name]['bucle_la_final']} bucle la t = {summary[name]['pasi']}")
        snapshots_figure(name, res, f"results/figures/ca_{name}_snapshots")
    growth_figure(series, "results/figures/ca_growth")

    # colonia mare: interiorul „mort” al coloniei Langton
    big = run_colony(LOOPS["langton"]["rule"], LOOPS["langton"]["pattern"], 360, 1500, every_copy=1,
                     min_cells=40, snapshots=[1500])
    g = big["snapshots"][1500]
    fig, ax = plt.subplots(figsize=(5, 5))
    from matplotlib.colors import ListedColormap
    ax.imshow(g, cmap=ListedColormap(CMAP), vmin=0, vmax=7, interpolation="nearest")
    ax.set_title(f"Colonia Langton la t = 1500: {big['series'][-1]['distinct']} bucle", fontsize=10)
    _clean(ax)
    savefig(fig, "results/figures/ca_langton_colony")
    summary["langton"]["colonie_1500"] = {"bucle": big["series"][-1]["distinct"], "celule": big["series"][-1]["cells"]}

    # perturbările
    rng = np.random.default_rng(31)
    jobs, refs = [], {}
    for name, L in LOOPS.items():
        ca = TableCA(RuleTable.from_file(L["rule"]))
        ref = ca.place(read_rle(L["pattern"]), shape=(L["size"], L["size"]))
        for _ in range(L["steps"]):
            ref = ca.step(ref)
        refs[name] = perturb_run(L["rule"], L["pattern"], L["size"], L["steps"], -5, (0, 0), 0, L["min_cells"], ref)
        refs[name]["cells0"] = int((read_rle(L["pattern"]) > 0).sum())
        for t0 in L["t0"][: 1 if a.quick else None]:
            cells, _, _, _, k = mother_cells(name, t0)
            if a.quick:
                cells = cells[:6]
            for cell in cells:
                jobs.append((name, t0, cell, 0, ref))
                jobs.append((name, t0, cell, int(rng.integers(1, k)), ref))
    print(f"{len(jobs)} perturbări, {a.workers} procese ...")
    with ProcessPoolExecutor(a.workers) as ex:
        rows = list(ex.map(_job, jobs, chunksize=4))
    pert = pd.DataFrame(rows)
    pert["kind"] = np.where(pert.new_state == 0, "stergere", "alta_stare")
    pert["outcome"] = [classify(r, refs[r["loop"]]) for r in pert.to_dict("records")]
    pert.to_csv(out / "perturbari.csv", index=False)
    for name in LOOPS:
        d = pert[pert.loop == name]
        summary[name]["referinta"] = {k: v for k, v in refs[name].items() if k != "identical_to_reference"}
        summary[name]["perturbari"] = {"n": int(len(d)),
                                       "rezultate_pct": (d.outcome.value_counts(normalize=True) * 100).round(1).to_dict(),
                                       "pe_t0": {int(t): (g.outcome.value_counts(normalize=True) * 100).round(1).to_dict()
                                                 for t, g in d.groupby("t0")}}
        print(f"{name}: {len(d)} perturbări ->", summary[name]["perturbari"]["rezultate_pct"])
    outcomes_figure(pert, "results/figures/ca_perturbations")
    outcome_map(pert, "langton", "results/figures/ca_langton_perturbation_map")
    (out / "rezumat.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Salvat results/ca/ și results/figures/ca_*.")


if __name__ == "__main__":
    main()
