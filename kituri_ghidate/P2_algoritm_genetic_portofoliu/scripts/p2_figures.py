"""Figurile și tabelele temei, plus exportul pentru vizualizare.

    python scripts/p2_figures.py          # după run_all.py (și moo_analysis.py, dynamics_sensitivity.py)

Produce:
    results/figures/convergence_<scen>   cel mai bun fezabil / optimul curent, pe generații (media pe 10 seed-uri)
    results/figures/controller_trace     p_mut, diversitatea și detecțiile într-o rulare
    results/figures/portfolio_map        portofoliul optim pe hartă, în fiecare stare (tm_A_40)
    results/figures/offline_error        eroarea offline pe variante și scenarii
    results/tables/main_table.md         tabelul principal (medie ± abatere)
    results/tables/comparisons_paired.md Wilcoxon pereche pe seed, IC bootstrap, Holm, A12
    vizualizare/data/*.js                datele pentru vizualizare/index.html
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from sada.config import load_config
from sada.p2.controller import DynamicGAController
from sada.p2.dynamic import ChangeSchedule
from sada.p2.exact import solve
from sada.p2.experiments import optima_for, run_baseline, run_ga
from sada.p2.problem import Problem
from sada.plotting import savefig, setup_style
from sada.stats import a12, fmt

OUT = Path("results")
VAR = {"greedy": "lacom (recalculat)", "aleator": "căutare aleatoare", "ag_static": "AG fără adaptare",
       "ag_hipermut": "AG + hipermutație", "ag_imigranti": "AG + imigranți", "ag_repornire": "AG + repornire parțială",
       "ag_arhiva": "AG + arhivă (v2)", "ag_static_pen": "AG cu penalizare (v2)",
       "ag_penalizare": "AG cu penalizare + hipermutație (v2)"}
VCOL = {"greedy": "0.35", "aleator": "0.7", "ag_static": "C1", "ag_hipermut": "C0", "ag_imigranti": "C2",
        "ag_repornire": "C4", "ag_arhiva": "C3", "ag_static_pen": "C5", "ag_penalizare": "C6"}
SCEN = {"tm_A_20": "20 de intervenții", "tm_A_40": "40 de intervenții",
        "tm_A_40_revenire": "40 de intervenții, bugetul revine"}
TYPE_COL = {"semafoare": "#e76f51", "intersectie": "#f4a261", "trecere": "#e9c46a", "zona30": "#8ab17d",
            "statie": "#2a9d8f", "bicicleta": "#264653", "microbuz": "#9b5de5", "park_ride": "#577590"}
TYPE_LAB = {"semafoare": "semaforizare adaptivă", "intersectie": "reorganizarea intersecției",
            "trecere": "trecere semaforizată la școală", "zona30": "zonă 30", "statie": "stație accesibilă",
            "bicicleta": "bandă de biciclete", "microbuz": "microbuz de cartier", "park_ride": "P+R"}


def holm(p):
    p = np.asarray(p, float)
    order, adj, run = np.argsort(p), np.empty(len(p)), 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(p) - k) * p[i]))
        adj[i] = run
    return adj


def boot_ci(d, n=4000, seed=0):
    m = np.random.default_rng(seed).choice(d, size=(n, len(d))).mean(1)
    return np.percentile(m, [2.5, 97.5])


def main_table(df, cfg):
    mets = cfg["figures"]["metrics"]
    lines = ["| Scenariu | Variantă | " + " | ".join(f"{m['label']}" + (f" [{m['unit']}]" if m.get("unit") else "")
                                                  for m in mets) + " |", "|---|---|" + "---|" * len(mets)]
    for s in cfg["scenarios"]:
        for v in cfg["variants"]:
            g = df[(df.scenario == s) & (df.variant == v)]
            lines.append(f"| {SCEN[s]} | {VAR[v]} | " + " | ".join(
                fmt(g[m["name"]].mean(), g[m["name"]].std(), m.get("decimals", 1)) for m in mets) + " |")
    (OUT / "tables").mkdir(parents=True, exist_ok=True)
    (OUT / "tables" / "main_table.md").write_text("Medie ± abatere standard pe 30 de seed-uri.\n\n" + "\n".join(lines) + "\n",
                                                  encoding="utf-8")


def paired_tests(df, cfg):
    mets = ["final_ratio", "offline_error", "recovery99_gen_mean"]
    comps = [(v, "ag_static") for v in ("ag_hipermut", "ag_imigranti", "ag_repornire", "ag_arhiva")] + \
            [("ag_static", "ag_static_pen"), ("ag_penalizare", "ag_static_pen"), ("ag_static", "greedy"),
             ("ag_static", "aleator")]
    rows = []
    for s in cfg["scenarios"]:
        for a, b in comps:
            for m in mets:
                A = df[(df.scenario == s) & (df.variant == a)].set_index("seed")[m]
                B = df[(df.scenario == s) & (df.variant == b)].set_index("seed")[m]
                d = (A - B).dropna()
                p = stats.wilcoxon(d, zero_method="zsplit").pvalue if np.any(np.abs(d) > 1e-12) else 1.0
                lo, hi = boot_ci(d.to_numpy())
                rows.append({"scenariu": s, "comparatie": f"{a} − {b}", "metrica": m, "A": A.mean(), "B": B.mean(),
                             "dif": d.mean(), "ic_low": lo, "ic_high": hi, "p": p, "A12": a12(A, B)})
    t = pd.DataFrame(rows)
    t["p_holm"] = holm(t.p)
    t.to_csv(OUT / "tables" / "comparisons_paired.csv", index=False)
    lines = [f"Wilcoxon cu semn, pereche pe seed (aceeași populație inițială), n = 30; IC 95% bootstrap; p corectat "
             f"Holm pe toate cele {len(t)} teste. Lacomul e determinist (aceeași valoare la toate seed-urile).\n",
             "| Scenariu | Comparație | Metrică | A | B | A − B [IC 95%] | p (Holm) | A12 |", "|---|---|---|---|---|---|---|---|"]
    for r in t.itertuples():
        lines.append(f"| {SCEN[r.scenariu]} | {r.comparatie} | {r.metrica} | {r.A:.4g} | {r.B:.4g} | {r.dif:+.3g} "
                     f"[{r.ic_low:+.3g}; {r.ic_high:+.3g}] | {r.p_holm:.2g} | {r.A12:.2f} |")
    (OUT / "tables" / "comparisons_paired.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def curves(cfg, scen, variants, seeds):
    sc = cfg["scenarios"][scen]
    states = optima_for(sc)
    starts = [s["from_generation"] for s in states]
    out = {}
    for v in variants:
        Y = []
        for seed in seeds:
            var = cfg["variants"][v]
            if var["method"] in ("greedy", "random"):
                h, _ = run_baseline(sc, var, cfg, np.random.default_rng(seed))
            else:
                _, _, h = run_ga(sc, var, cfg, np.random.default_rng(seed))
            y = []
            for r in h:
                opt = states[np.searchsorted(starts, r["generation"], side="right") - 1]["optimum"]
                y.append((r["best_objective"] if r["best_feasible"] else 0) / opt)
            Y.append(y)
        out[v] = np.array(Y)
    return out, starts


def convergence_figures(cfg):
    vs = ["ag_static", "ag_hipermut", "ag_arhiva", "ag_static_pen", "ag_penalizare", "greedy"]
    data = {}
    for scen in cfg["scenarios"]:
        C, starts = curves(cfg, scen, vs, range(cfg["experiment"]["base_seed"], cfg["experiment"]["base_seed"] + 10))
        data[scen] = {v: C[v].mean(0).tolist() for v in vs}
        fig, axes = plt.subplots(1, len(starts), figsize=(3.2 * len(starts), 3.4), sharey=True)
        for ax, g0 in zip(axes, starts):
            g1 = g0 + 30
            for v in vs:
                y = C[v].mean(0)
                ax.plot(range(g0, g1), y[g0:g1], color=VCOL[v], lw=1.6 if v != "greedy" else 1.0,
                        ls="--" if "pen" in v else "-", label=VAR[v])
            ax.axhline(1, color="k", lw=0.7, ls=":")
            ax.axhline(0.95, color="0.6", lw=0.7, ls=":")
            ax.set_title("start" if g0 == 0 else f"după schimbarea de la g = {g0}", fontsize=9)
            ax.set_xlabel("Generație")
        axes[0].set_ylabel("Cel mai bun fezabil / optimul curent")
        axes[0].set_ylim(0.6, 1.01)
        axes[-1].legend(fontsize=6, loc="lower right")
        fig.suptitle(f"Revenirea după schimbări: {SCEN[scen]} (media pe 10 seed-uri, primele 30 de generații ale fiecărei stări)",
                     fontsize=10)
        fig.tight_layout(rect=(0, 0, 1, 0.92))
        savefig(fig, OUT / "figures" / f"convergence_{scen}")
    return data


def controller_trace(cfg):
    sc = cfg["scenarios"]["tm_A_40_revenire"]
    seed = cfg["experiment"]["base_seed"]
    ga, ctrl, h = run_ga(sc, cfg["variants"]["ag_hipermut"], cfg, np.random.default_rng(seed),
                         log_path=OUT / "logs" / "tm_A_40_revenire_hipermut.jsonl")
    g = [r["generation"] for r in h]
    states = optima_for(sc)
    starts = [s["from_generation"] for s in states]
    opt = [states[np.searchsorted(starts, x, side="right") - 1]["optimum"] for x in g]
    fig, axes = plt.subplots(3, 1, figsize=(8, 6), sharex=True)
    axes[0].plot(g, [r["best_objective"] for r in h], color="C0", label="cel mai bun fezabil")
    axes[0].step(g, opt, where="post", color="k", ls=":", label="optimul exact")
    axes[0].set_ylabel("Valoare")
    axes[1].plot(g, [r["p_mut"] for r in h], color="C3")
    axes[1].set_ylabel("p_mut")
    axes[2].plot(g, [r["diversity"] for r in h], color="C2")
    axes[2].set_ylabel("Diversitate")
    for ax in axes:
        for d in ctrl.k.state["detections"]:
            ax.axvline(d, color="C3", lw=0.8, alpha=0.6)
    axes[0].plot([], [], color="C3", lw=0.8, label="schimbare detectată")
    axes[0].legend(fontsize=8)
    axes[2].set_xlabel("Generație")
    fig.suptitle("Controllerul MAPE-K într-o rulare (40 de intervenții, bugetul −30%, revine, −30%)", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    savefig(fig, OUT / "figures" / "controller_trace")


def portfolio_map(cfg):
    sc = cfg["scenarios"]["tm_A_40"]
    raw = json.loads(Path(sc["instance"]).read_text(encoding="utf-8"))
    items = {it["id"]: it for it in raw["items"]}
    zones = gpd.read_file("data/raw/timisoara/zone.geojson")
    weak = gpd.read_file("data/raw/timisoara/zone_acces_slab.geojson")
    p = Problem.from_json(sc["instance"])
    sched = ChangeSchedule.from_json(sc["changes"])
    titles = ["inițial", "bugetul −30%", f"fără {sched.changes[1]['id']}", "ponderi 50/50"]
    fig, axes = plt.subplots(1, 4, figsize=(17, 5.2))
    for k, ax in enumerate(axes):
        if k:
            p.apply_change(sched.changes[k - 1])
        x, v = solve(p)
        zones.boundary.plot(ax=ax, color="0.85", lw=0.4)
        weak.plot(ax=ax, color="#f4a261", alpha=0.18)
        for i, pid in enumerate(p.ids):
            it = items[pid]
            col = TYPE_COL[it["type"]]
            chosen = bool(x[i])
            if "line" in it:
                xy = np.array(it["line"])
                ax.plot(xy[:, 0], xy[:, 1], color=col, lw=3 if chosen else 1, alpha=1 if chosen else 0.25)
            else:
                ax.scatter(it["lon"], it["lat"], s=(70 if chosen else 22) * (1 + it["cost"] / 1.5e6), color=col,
                           alpha=1 if chosen else 0.25, edgecolor="k" if chosen else "none", lw=0.6, zorder=3)
            if not p.available[i]:
                ax.scatter(it["lon"], it["lat"], marker="x", s=90, color="k", zorder=4)
        ax.set_title(f"{titles[k]}: {int(x.sum())} intervenții, {p.cost @ x / 1e6:.1f} mil. EUR\n"
                     f"(buget {p.budget / 1e6:.1f}), valoare {v:.0f}", fontsize=9)
        ax.set_aspect(1 / np.cos(np.radians(45.75)))
        ax.set_xticks([]), ax.set_yticks([])
        ax.set_xlabel(""), ax.set_ylabel("")
        for spn in ax.spines.values():
            spn.set_visible(False)
    for t, c in TYPE_COL.items():
        axes[0].scatter([], [], color=c, label=TYPE_LAB[t])
    axes[0].fill([], [], color="#f4a261", alpha=0.3, label="cartiere cu acces slab")
    axes[0].legend(fontsize=6, loc="lower left")
    fig.suptitle("Portofoliul optim (exact, MILP) în fiecare stare: plin = finanțat, estompat = nefinanțat", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    savefig(fig, OUT / "figures" / "portfolio_map")


def offline_figure(df, cfg):
    vs = [v for v in cfg["variants"] if v != "aleator"]
    fig, ax = plt.subplots(figsize=(11, 3.6))
    w = 0.8 / len(vs)
    for j, v in enumerate(vs):
        m = [df[(df.scenario == s) & (df.variant == v)].offline_error.mean() for s in cfg["scenarios"]]
        e = [1.96 * df[(df.scenario == s) & (df.variant == v)].offline_error.std() / np.sqrt(30) for s in cfg["scenarios"]]
        ax.bar(np.arange(len(m)) + (j - len(vs) / 2 + 0.5) * w, m, w, yerr=e, color=VCOL[v], label=VAR[v], capsize=2)
    ax.set_xticks(range(len(cfg["scenarios"])), [SCEN[s] for s in cfg["scenarios"]])
    ax.set_ylabel("Eroarea offline [%]")
    ax.set_title("Eroarea offline: media pe generații a distanței față de optimul curent (30 de seed-uri, IC 95%)",
                 fontsize=10)
    ax.legend(fontsize=7, ncol=3)
    savefig(fig, OUT / "figures" / "offline_error")


def export_viz(cfg, df, conv):
    vd = Path("vizualizare/data")
    vd.mkdir(parents=True, exist_ok=True)
    inst = {}
    for scen in ("tm_A_20", "tm_A_40"):
        inst[scen] = json.loads(Path(cfg["scenarios"][scen]["instance"]).read_text(encoding="utf-8"))
    changes = {s: json.loads(Path(cfg["scenarios"][s]["changes"]).read_text(encoding="utf-8"))["changes"]
               for s in cfg["scenarios"]}

    def simple(path):
        g = gpd.read_file(path).to_crs(3844)
        g["geometry"] = g.geometry.simplify(40)
        return json.loads(g.to_crs(4326).to_json(drop_id=True))
    data = {"instances": inst, "changes": changes, "optima": {s: optima_for(cfg["scenarios"][s]) for s in cfg["scenarios"]},
            "ga": cfg["ga"], "controller": cfg["controller"], "types": TYPE_LAB, "type_colors": TYPE_COL,
            "zones": simple("data/raw/timisoara/zone.geojson"), "weak": simple("data/raw/timisoara/zone_acces_slab.geojson")}
    (vd / "portfolio.js").write_text("window.P2_DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                     encoding="utf-8")
    mets = [m["name"] for m in cfg["figures"]["metrics"]]
    summ = df.groupby(["scenario", "variant"], sort=False)[mets].agg(["mean", "std"]).reset_index()
    summ.columns = ["_".join(c).strip("_") for c in summ.columns]
    res = {"summary": json.loads(summ.to_json(orient="records")), "labels": {"scen": SCEN, "var": VAR},
           "convergence": conv}
    for name, p in [("moo", "results/moo/summary.json"), ("dynamics", "results/dynamics/summary.json")]:
        if Path(p).exists():
            res[name] = json.loads(Path(p).read_text(encoding="utf-8"))
    (vd / "results.js").write_text("window.P2_RES = " + json.dumps(res, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                   encoding="utf-8")


def main():
    cfg = load_config("config/default.yaml")
    df = pd.read_csv(OUT / "results.csv")
    setup_style()
    main_table(df, cfg)
    paired_tests(df, cfg)
    conv = convergence_figures(cfg)
    controller_trace(cfg)
    portfolio_map(cfg)
    offline_figure(df, cfg)
    export_viz(cfg, df, conv)
    print("Figuri în results/figures/, tabele în results/tables/, date pentru vizualizare în vizualizare/data/.")


if __name__ == "__main__":
    main()
