"""Figurile și tabelele temei, plus exportul pentru vizualizare.

    python scripts/p4_figures.py          # după run_all.py (și, opțional, sensitivity.py)

Produce:
    results/figures/headways_s0_vs_ga      intervalele pe linie: S0, regula, algoritmul genetic (bare grupate)
    results/figures/heatmap_<scen>         gradul de încărcare linii × ferestre: S0, regula, GA
    results/figures/map_network            liniile, stațiile, populația acoperită, zonele cu acces slab
    results/figures/timeline_<scen>        încărcarea liniilor afectate în timp, cu deciziile marcate
    results/figures/tradeoff               așteptare vs. pasageri peste capacitate, pe variante
    results/figures/budget_by_mode         orele-vehicul pe mod și fereastră (închiderea liniei)
    results/tables/main_table.md           tabelul principal (medie ± abatere)
    results/tables/comparisons_paired.md   Wilcoxon pereche pe seed, IC bootstrap, Holm, A12
    vizualizare/data/*.js                  datele pentru vizualizare/index.html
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
from sada.p4.coverage import covered_mask, well_served_stops
from sada.p4.experiments import context, simulate, substitutes, zone_routes
from sada.p4.gtfs_io import load_feed
from sada.plotting import savefig, setup_style
from sada.stats import a12, fmt
from sada.timeline import plot_timeline, read_log

OUT = Path("results")
VAR = {"orar_fix": "orarul S0", "regula": "regula simplă", "alg_genetic": "algoritm genetic",
       "ga_predictiv": "GA predictiv (v2)", "optim_exact": "optim exact (v2)", "oracol": "oracol (limită)"}
VCOL = {"orar_fix": "0.45", "regula": "C1", "alg_genetic": "C0", "ga_predictiv": "C2", "optim_exact": "C4", "oracol": "C3"}
SCEN = {"s0_normal": "zi normală", "inchidere_linie": "tramvaiul 2 închis de la 07:30",
        "cerere_zona_20": "+20% cerere, Complexul Studențesc, de la 07:45"}
MODE_COL = {"tramvai": "#e3a900", "troleibuz": "#d62828", "autobuz": "#1f77b4"}


def short(r):
    return r.split("_")[-1].replace("5C", "5c")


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


# ---- tabele ----------------------------------------------------------------------------
def main_table(df, cfg):
    mets = cfg["figures"]["metrics"]
    lines = ["| Scenariu | Variantă | " + " | ".join(f"{m['label']} [{m['unit']}]" for m in mets) + " |",
             "|---|---|" + "---|" * len(mets)]
    for s in cfg["scenarios"]:
        for v in cfg["variants"]:
            g = df[(df.scenario == s) & (df.variant == v)]
            cells = [fmt(g[m["name"]].mean(), g[m["name"]].std(), m.get("decimals", 1)) for m in mets]
            lines.append(f"| {SCEN[s]} | {VAR[v]} | " + " | ".join(cells) + " |")
    (OUT / "tables").mkdir(parents=True, exist_ok=True)
    (OUT / "tables" / "main_table.md").write_text("Medie ± abatere standard pe 20 de seed-uri (cererea realizată "
                                                  "e Poisson în jurul modelului).\n\n" + "\n".join(lines) + "\n",
                                                  encoding="utf-8")


def paired_tests(df, cfg):
    mets = ["crowded_pax_pct", "overcrowded_trip_pct", "mean_wait_min", "coverage_pct", "vehicle_hours"]
    comps = [("regula", "orar_fix"), ("alg_genetic", "orar_fix"), ("alg_genetic", "regula"),
             ("ga_predictiv", "alg_genetic"), ("optim_exact", "ga_predictiv"), ("oracol", "ga_predictiv")]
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
                             "dif": d.mean(), "dif_pct": 100 * d.mean() / abs(B.mean()) if B.mean() else np.nan,
                             "ic_low": lo, "ic_high": hi, "p": p, "A12": a12(A, B)})
    t = pd.DataFrame(rows)
    t["p_holm"] = holm(t.p)
    t.to_csv(OUT / "tables" / "comparisons_paired.csv", index=False)
    lines = ["Wilcoxon cu semn, pereche pe seed (aceeași cerere realizată în toate variantele), n = 20; IC 95% "
             "bootstrap pentru diferența medie; p corectat Holm pe toate cele "
             f"{len(t)} teste.\n", "| Scenariu | Comparație | Metrică | A | B | A − B [IC 95%] | Δ% | p (Holm) | A12 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in t.itertuples():
        lines.append(f"| {SCEN[r.scenariu]} | {r.comparatie} | {r.metrica} | {r.A:.3f} | {r.B:.3f} | {r.dif:+.3f} "
                     f"[{r.ic_low:+.3f}; {r.ic_high:+.3f}] | {r.dif_pct:+.1f}% | {r.p_holm:.2g} | {r.A12:.2f} |")
    (OUT / "tables" / "comparisons_paired.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---- figuri ----------------------------------------------------------------------------
def traces(cfg):
    seed = cfg["experiment"]["base_seed"]
    out = {}
    for s in cfg["scenarios"]:
        for v in cfg["variants"]:
            log = OUT / "logs" / f"{s}_{v}.jsonl" if v in ("regula", "alg_genetic", "ga_predictiv") else None
            m, tr = simulate(cfg, cfg["scenarios"][s], cfg["variants"][v], np.random.default_rng(seed), seed,
                             log_path=log, record=True)
            out[(s, v)] = (m, tr)
    return out


def headways_figure(cfg, tr):
    base, _, _ = context(cfg)
    R = base.routes
    fig, ax = plt.subplots(figsize=(11, 3.6))
    vs = ["orar_fix", "regula", "alg_genetic"]
    for j, v in enumerate(vs):
        T = tr[("s0_normal", v)][1]["trace"]
        hw = [np.mean([15 / t["trips"][r] for t in T[1:]]) for r in R]
        ax.bar(np.arange(len(R)) + (j - 1) * 0.27, hw, 0.27, color=VCOL[v], label=VAR[v])
    ax.axhline(cfg["controller"]["max_headway_min"], color="k", ls=":", lw=1)
    ax.text(len(R) - 0.5, cfg["controller"]["max_headway_min"], " interval maxim", va="bottom", ha="right", fontsize=8)
    ax.set_xticks(range(len(R)), [f"{short(r)}\n{base.mode[r][:4]}." for r in R], fontsize=8)
    ax.set_ylabel("Interval mediu [min]")
    ax.set_title("Intervalele pe linie, zi normală (media ferestrelor 07:15–09:00, seed de bază)", fontsize=10)
    ax.legend(fontsize=8)
    savefig(fig, OUT / "figures" / "headways_s0_vs_ga")


def heatmaps(cfg, tr):
    base, _, _ = context(cfg)
    R = base.routes
    for s in cfg["scenarios"]:
        fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), sharey=True)
        for ax, v in zip(axes, ["orar_fix", "regula", "alg_genetic"]):
            T = tr[(s, v)][1]["trace"]
            M = np.array([[t["load"].get(r) if t["load"].get(r) is not None else np.nan for t in T] for r in R], float)
            im = ax.imshow(M, aspect="auto", cmap="RdYlGn_r", vmin=0, vmax=1.6)
            for (i, j), val in np.ndenumerate(M):
                if np.isfinite(val):
                    ax.text(j, i, f"{val:.2f}".lstrip("0"), ha="center", va="center", fontsize=6,
                            color="w" if val > 1.25 or val < 0.15 else "k")
            ax.set_title(VAR[v], fontsize=10)
            ax.set_xticks(range(8), [f"{7 + w // 4}:{15 * (w % 4):02d}" for w in range(8)], rotation=45, fontsize=8)
            ax.grid(False)
        axes[0].set_yticks(range(len(R)), [f"{short(r)} ({base.mode[r][:4]}.)" for r in R], fontsize=8)
        fig.colorbar(im, ax=axes, label="Grad de încărcare (secțiunea de vârf)", shrink=0.85)
        fig.suptitle(f"Gradul de încărcare pe linii și ferestre: {SCEN[s]}", fontsize=10)
        savefig(fig, OUT / "figures" / f"heatmap_{s}")


def route_shapes(cfg, routes):
    feed = load_feed(cfg["gtfs"]["dir"])
    sh = pd.read_csv(Path(cfg["gtfs"]["dir"]) / "shapes.txt", dtype={"shape_id": str})
    trips = feed["trips"]
    out = {}
    for r in routes:
        t = trips[(trips.route_id == r) & (trips.direction_id == "0")]
        sid = t.shape_id.value_counts().index[0]
        pts = sh[sh.shape_id == sid].sort_values("shape_pt_sequence", key=lambda x: x.astype(int))
        out[r] = pts[["shape_pt_lon", "shape_pt_lat"]].astype(float).to_numpy()
    return out


def map_figure(cfg, tr):
    base, sr, grid = context(cfg)
    shapes = route_shapes(cfg, base.routes)
    zones = gpd.read_file(cfg["data"]["zones"])
    weak = gpd.read_file(cfg["data"]["weak_zones"])
    c = cfg["controller"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.5))
    for ax, v in zip(axes, ["orar_fix", "alg_genetic"]):
        T = tr[("s0_normal", v)][1]["trace"][-1]
        ok = well_served_stops(sr, {r: 15 / x for r, x in T["trips"].items() if x > 0}, c["coverage_headway_min"])
        cov = covered_mask(grid, ok, c["coverage_radius_m"])
        zones.boundary.plot(ax=ax, color="0.8", lw=0.5)
        weak.plot(ax=ax, color="#f4a261", alpha=0.25)
        ax.scatter(grid.lon[~cov], grid.lat[~cov], s=grid.population[~cov] / 60, color="#d62828", alpha=0.45, lw=0)
        ax.scatter(grid.lon[cov], grid.lat[cov], s=grid.population[cov] / 60, color="#2a9d8f", alpha=0.35, lw=0)
        for r, xy in shapes.items():
            ax.plot(xy[:, 0], xy[:, 1], color=MODE_COL[base.mode[r]], lw=1.4, alpha=0.85)
            ax.text(xy[len(xy) // 2, 0], xy[len(xy) // 2, 1], short(r), fontsize=7, fontweight="bold",
                    color=MODE_COL[base.mode[r]], bbox=dict(facecolor="w", edgecolor="none", pad=0.5, alpha=0.7))
        share = grid.population[cov].sum() / grid.population.sum()
        ax.set_title(f"{VAR[v]}, 08:45: {share:.1%} din populație acoperită", fontsize=10)
        ax.set_aspect(1 / np.cos(np.radians(45.75)))
        ax.set_xticks([]), ax.set_yticks([])
        ax.set_xlabel("")
        ax.set_ylabel("")
        for sp in ax.spines.values():
            sp.set_visible(False)
    for lab, col in [("tramvai", MODE_COL["tramvai"]), ("troleibuz", MODE_COL["troleibuz"]), ("autobuz", MODE_COL["autobuz"])]:
        axes[0].plot([], [], color=col, lw=2, label=lab)
    axes[0].scatter([], [], color="#2a9d8f", label="populație acoperită (400 m, ≤ 20 min)")
    axes[0].scatter([], [], color="#d62828", label="neacoperită")
    axes[0].fill([], [], color="#f4a261", alpha=0.4, label="cartiere cu acces slab")
    axes[0].legend(fontsize=7, loc="lower left")
    fig.tight_layout()
    savefig(fig, OUT / "figures" / "map_network")


def timeline_figures(cfg, tr):
    _, sr, _ = context(cfg)
    base, _, _ = context(cfg)
    cases = {"cerere_zona_20": zone_routes(cfg, sr, cfg["scenarios"]["cerere_zona_20"]["demand_increase"]["zone"],
                                           base.routes),
             "inchidere_linie": sorted(substitutes(sr, "R_TV_2", base.routes), key=lambda r: -substitutes(
                 sr, "R_TV_2", base.routes)[r])[:2]}
    for s, lines in cases.items():
        T = tr[(s, "alg_genetic")][1]["trace"]
        T0 = tr[(s, "orar_fix")][1]["trace"]
        log = read_log(OUT / "logs" / f"{s}_alg_genetic.jsonl")
        log["t"] = log["t"] + 1          # decizia de la sfârșitul ferestrei w intră în vigoare în w+1
        r = max(lines, key=lambda q: np.nanmax([t["load"].get(q) or 0 for t in T0]))
        x = [t["w"] for t in T]
        start = 3 if s == "cerere_zona_20" else 2
        plot_timeline(x, [t["load"][r] for t in T], log, OUT / "figures" / f"timeline_{s}",
                      ylabel=f"Gradul de încărcare, linia {short(r)}", xlabel="Fereastra de 15 min (0 = 07:00)",
                      label="algoritm genetic", perturbations=[(start - 0.5, 7.5, SCEN[s])],
                      extra_series={"orarul S0": (x, [t["load"][r] for t in T0])},
                      action_text=lambda a: f"{short(r)}: {a.get('curse_pe_ora_delta', {}).get(r, 0):+g}/h",
                      title=f"Adaptarea în timp: {SCEN[s]}")


def tradeoff_figure(df, cfg):
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.6), sharey=False)
    for ax, s in zip(axes, cfg["scenarios"]):
        for v in cfg["variants"]:
            g = df[(df.scenario == s) & (df.variant == v)]
            ax.errorbar(g.mean_wait_min.mean(), g.crowded_pax_pct.mean(), xerr=g.mean_wait_min.std(),
                        yerr=g.crowded_pax_pct.std(), fmt="o", color=VCOL[v], label=VAR[v], capsize=2)
        ax.set_title(SCEN[s], fontsize=9)
        ax.set_xlabel("Timp mediu de așteptare [min]")
    axes[0].set_ylabel("Pasageri peste capacitate [%]")
    axes[0].legend(fontsize=7)
    fig.tight_layout()
    savefig(fig, OUT / "figures" / "tradeoff")


def budget_figure(cfg, tr):
    base, _, _ = context(cfg)
    modes = ["tramvai", "troleibuz", "autobuz"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.2), sharey=False)
    for ax, mo in zip(axes, modes):
        for v in ["orar_fix", "regula", "alg_genetic"]:
            T = tr[("inchidere_linie", v)][1]["trace"]
            y = [sum(t["trips"][r] * base.vh_per_trip[r] for r in base.routes if base.mode[r] == mo) for t in T]
            ax.step(range(8), y, where="mid", color=VCOL[v], label=VAR[v])
        ax.axhline(base.budget_mode[mo], color="k", ls=":", lw=1)
        ax.set_title(f"{mo}: bugetul {base.budget_mode[mo]:.2f} ore-vehicul / fereastră", fontsize=9)
        ax.set_xlabel("Fereastra (0 = 07:00)")
    axes[0].set_ylabel("Ore-vehicul folosite")
    axes[0].legend(fontsize=7)
    fig.suptitle("Orele-vehicul pe mod, cu tramvaiul 2 închis de la 07:30 (vehiculele lui rămân disponibile)", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    savefig(fig, OUT / "figures" / "budget_by_mode")


# ---- exportul pentru vizualizare ------------------------------------------------------------
def export_viz(cfg, df, tr):
    base, sr, grid = context(cfg)
    shapes = route_shapes(cfg, base.routes)
    routes_df = pd.read_csv(Path(cfg["gtfs"]["dir"]) / "routes.txt", dtype=str).set_index("route_id")
    lines = []
    for r in base.routes:
        xy = shapes[r]
        step = max(1, len(xy) // 220)
        stp = sr[sr.route_id == r]
        lines.append({"id": r, "name": short(r), "mode": base.mode[r], "long": routes_df.loc[r, "route_long_name"],
                      "color": "#" + routes_df.loc[r, "route_color"], "shape": np.round(xy[::step], 5).tolist(),
                      "stops": np.round(stp[["stop_lon", "stop_lat"]].to_numpy(float), 5).tolist(),
                      "trips0": base.trips[r], "vh": base.vh_per_trip[r], "cap": base.capacity[r],
                      "demand": [base.demand[(r, w)] for w in range(8)],
                      "dur": float(pd.read_csv("data/s0_trips.csv").query("route_id == @r").duration_s.mean() / 60)})
    sub = substitutes(sr, "R_TV_2", base.routes)
    zr = zone_routes(cfg, sr, cfg["scenarios"]["cerere_zona_20"]["demand_increase"]["zone"], base.routes)
    others = sr[~sr.route_id.isin(base.routes)]
    def simple(path):       # poligoane simplificate la ~30 m, ca fișierul să rămână mic
        g = gpd.read_file(path).to_crs(3844)
        g["geometry"] = g.geometry.simplify(30)
        return json.loads(g.to_crs(4326).to_json(drop_id=True))
    zones = simple(cfg["data"]["zones"])
    data = {"lines": lines, "budget_mode": base.budget_mode,
            "params": {k: cfg["controller"][k] for k in ("overload", "underuse", "max_headway_min", "coverage_radius_m",
                                                         "coverage_headway_min")} | cfg["allocation"] | {"ga": cfg["ga"]},
            "closure": {"route": "R_TV_2", "from_w": 2, "substitutes": sub},
            "zone": {"name": cfg["scenarios"]["cerere_zona_20"]["demand_increase"]["zone"], "routes": zr, "from_w": 3,
                     "factor": 1.2},
            "grid": np.round(grid[["lon", "lat", "population"]].to_numpy(float), 5).tolist(),
            "grid_weak": grid["weak"].astype(int).tolist(),
            "grid_xy": np.round(grid[["x_m", "y_m"]].to_numpy(float), 1).tolist(),
            "stops_sel": [[r, float(x), float(y)] for r, x, y in sr[sr.route_id.isin(base.routes)][["route_id", "x_m", "y_m"]].itertuples(index=False)],
            "stops_other": [[float(x), float(y), float(h)] for x, y, h in others[["x_m", "y_m", "headway_min"]].itertuples(index=False)],
            "zones": zones,
            "weak": simple(cfg["data"]["weak_zones"])}
    vd = Path("vizualizare/data")
    vd.mkdir(parents=True, exist_ok=True)
    (vd / "network.js").write_text("window.P4_NET = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                   encoding="utf-8")
    mets = [m["name"] for m in cfg["figures"]["metrics"]]
    summ = df.groupby(["scenario", "variant"], sort=False)[mets].agg(["mean", "std"]).reset_index()
    summ.columns = ["_".join(c).strip("_") for c in summ.columns]
    res = {"summary": json.loads(summ.to_json(orient="records")), "labels": {"scen": SCEN, "var": VAR},
           "traces": {f"{s}|{v}": [{"w": t["w"], "trips": t["trips"], "load": t["load"]} for t in tr[(s, v)][1]["trace"]]
                      for (s, v) in tr if v in ("orar_fix", "regula", "alg_genetic")}}
    for p in ["results/sensitivity/ga_vs_exact.json"]:
        if Path(p).exists():
            res["ga_vs_exact"] = json.loads(Path(p).read_text(encoding="utf-8"))
    (vd / "results.js").write_text("window.P4_RES = " + json.dumps(res, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                   encoding="utf-8")


def main():
    cfg = load_config("config/default.yaml")
    df = pd.read_csv(OUT / "results.csv")
    setup_style()
    main_table(df, cfg)
    paired_tests(df, cfg)
    tr = traces(cfg)
    headways_figure(cfg, tr)
    heatmaps(cfg, tr)
    map_figure(cfg, tr)
    timeline_figures(cfg, tr)
    tradeoff_figure(df, cfg)
    budget_figure(cfg, tr)
    export_viz(cfg, df, tr)
    print("Figuri în results/figures/, tabele în results/tables/, date pentru vizualizare în vizualizare/data/.")


if __name__ == "__main__":
    main()
