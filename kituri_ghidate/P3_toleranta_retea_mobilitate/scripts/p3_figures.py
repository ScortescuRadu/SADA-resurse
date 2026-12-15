"""Figurile și tabelele temei, plus exportul pentru vizualizare.

    python scripts/p3_figures.py          # după run_all.py (și, opțional, loops_analysis.py, sensitivity.py)

Produce:
    results/figures/robustness_curve      perechi servite / accesibile vs. fracțiunea de muchii eliminate
    results/figures/resilience_<scen>     procentul de perechi servite pe cicluri, pe variante
    results/figures/map_<scen>            harta: muchii căzute, rute de rezervă, rute recalculate
    results/figures/levels_by_scenario    cine servește perechile la final (nivel 0/2/3, neservite)
    results/figures/cost_vs_service       timpul de calcul al buclei vs. perechile servite
    results/figures/vulnerable_pairs      perechile fără rezervă disjunctă și străzile-punte
    results/figures/timeline_inundatie    figura „adaptarea în timp” din jurnalul controllerului
    results/tables/main_table.md          tabelul principal (medie ± abatere)
    results/tables/comparisons_paired.md  Wilcoxon pereche pe seed, IC bootstrap, Holm, A12
    results/tables/backups.md             acoperirea rutelor de rezervă
    vizualizare/data/*.js                 datele pentru vizualizare/index.html
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from scipy import stats

from sada.config import load_config
from sada.p3.experiments import context, simulate
from sada.p3.recovery import street_lanes
from sada.plotting import savefig, setup_style
from sada.stats import a12, fmt
from sada.timeline import plot_timeline, read_log

VAR_LABEL = {"fara_recuperare": "fără recuperare", "doar_nivel2": "doar nivelul 2", "nivele_1_3": "nivelurile 1–3",
             "nivele_1_3_v2": "nivelurile 1–3 (v2)", "recalculare_totala": "recalculare totală"}
VAR_COLOR = {"fara_recuperare": "0.45", "doar_nivel2": "C1", "nivele_1_3": "C0", "nivele_1_3_v2": "C2",
             "recalculare_totala": "C3"}
SCEN_LABEL = {"aleator": "aleator 10%", "tintit": "țintit 10%", "tintit_adaptiv": "țintit adaptiv 10%",
              "inundatie": "inundație (Bega, aval)", "rauri": "poduri centrale închise", "central": "coridor central"}
GROUP = ["inundatie", "rauri", "central"]
OUT = Path("results")


def holm(p):
    p = np.asarray(p, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    run = 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (len(p) - r) * p[i]))
        adj[i] = run
    return adj


def boot_ci(d, n=4000, seed=0):
    rng = np.random.default_rng(seed)
    m = rng.choice(d, size=(n, len(d)), replace=True).mean(1)
    return np.percentile(m, [2.5, 97.5])


# ---- tabele ---------------------------------------------------------------------
def main_table(df, cfg):
    mets = [m for m in cfg["figures"]["metrics"]]
    lines = ["| Scenariu | Variantă | " + " | ".join(f"{m['label']} [{m['unit']}]" if m.get("unit") else m["label"]
                                                  for m in mets) + " |",
             "|---|---|" + "---|" * len(mets)]
    for s in cfg["scenarios"]:
        for v in cfg["variants"]:
            g = df[(df.scenario == s) & (df.variant == v)]
            cells = []
            for m in mets:
                x = g[m["name"]].dropna()
                if not len(x):
                    cells.append("–")
                elif len(x) == 1 or x.std() < 1e-9:
                    cells.append(f"{x.mean():.{m.get('decimals', 1)}f}".replace(".", ","))
                else:
                    cells.append(fmt(x.mean(), x.std(), m.get("decimals", 1)))
            lines.append(f"| {SCEN_LABEL[s]} | {VAR_LABEL[v]} | " + " | ".join(cells) + " |")
    (OUT / "tables").mkdir(parents=True, exist_ok=True)
    (OUT / "tables" / "main_table.md").write_text(
        "Medie ± abatere standard pe 20 de seed-uri; scenariile în grup și cele țintite sunt deterministe "
        "(o singură valoare).\n\n" + "\n".join(lines) + "\n", encoding="utf-8")


def paired_tests(df, cfg):
    """Pe scenariul aleator, aceleași seed-uri dau aceleași muchii căzute în toate variantele,
    deci comparațiile sunt pereche (Wilcoxon cu semn). Celelalte scenarii sunt deterministe:
    raportăm diferența exactă."""
    mets = ["od_connected_pct", "priority_connected_pct", "cost_increase_pct", "recovery_steps",
            "resilience_loss", "ctrl_time_ms"]
    comps = [("nivele_1_3", "fara_recuperare"), ("nivele_1_3", "doar_nivel2"), ("nivele_1_3_v2", "nivele_1_3"),
             ("recalculare_totala", "nivele_1_3")]
    rows = []
    for s in cfg["scenarios"]:
        for a, b in comps:
            for m in mets:
                A = df[(df.scenario == s) & (df.variant == a)].set_index("seed")[m]
                B = df[(df.scenario == s) & (df.variant == b)].set_index("seed")[m]
                j = A.index.intersection(B.index)
                d = (A[j] - B[j]).dropna()
                if not len(d):
                    continue
                det = A[j].std() < 1e-9 and B[j].std() < 1e-9
                if det:
                    p, lo, hi = np.nan, d.mean(), d.mean()
                else:
                    p = stats.wilcoxon(d, zero_method="zsplit").pvalue if np.any(d != 0) else 1.0
                    lo, hi = boot_ci(d.to_numpy())
                rows.append({"scenariu": s, "comparatie": f"{a} − {b}", "metrica": m, "n": len(d),
                             "medie_A": A[j].mean(), "medie_B": B[j].mean(), "dif": d.mean(), "ic_low": lo,
                             "ic_high": hi, "p": p, "A12": a12(A[j].dropna(), B[j].dropna()), "determinist": det})
    t = pd.DataFrame(rows)
    mask = t.p.notna()
    t.loc[mask, "p_holm"] = holm(t.loc[mask, "p"])
    t.to_csv(OUT / "tables" / "comparisons_paired.csv", index=False)
    lines = ["Scenariul aleator: Wilcoxon cu semn, pereche pe seed (n = 20), IC 95% bootstrap pentru diferența "
             "medie, p corectat Holm pe toate testele. Celelalte scenarii sunt deterministe: diferența e exactă.\n",
             "| Scenariu | Comparație | Metrică | A | B | A − B [IC 95%] | p (Holm) | A12 |", "|---|---|---|---|---|---|---|---|"]
    for r in t.itertuples():
        ci = "exact" if r.determinist else f"[{r.ic_low:+.2f}; {r.ic_high:+.2f}]"
        p = "–" if np.isnan(r.p) else f"{r.p_holm:.2g}"
        lines.append(f"| {SCEN_LABEL[r.scenariu]} | {r.comparatie} | {r.metrica} | {r.medie_A:.2f} | {r.medie_B:.2f} | "
                     f"{r.dif:+.2f} {ci} | {p} | {r.A12:.2f} |")
    (OUT / "tables" / "comparisons_paired.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return t


def backup_table(cfg):
    G, pairs, imp, R = context(cfg)
    _, _, _, R2 = context(cfg, cfg["variants"]["nivele_1_3_v2"])
    U = nx.Graph(G.to_undirected())
    cut = {frozenset(e) for e in nx.bridges(U)}
    nob = [od for od, r in R.items() if r["backup"] is None]
    via_cut = sum(any(frozenset(e) in cut for e in zip(R[od]["primary"][:-1], R[od]["primary"][1:])) for od in nob)
    one_way = sum((G.out_degree(od[0]) == 1 or G.in_degree(od[1]) == 1) for od in nob)
    src2 = Counter(r["backup_source"] for r in R2.values())
    shared = [r["backup_shared"] for r in R2.values() if r["backup_source"] == "parțial disjunctă"]
    det = [routes_len(G, R[od]["backup"]) / routes_len(G, R[od]["primary"]) - 1 for od in R if R[od]["backup"]]
    info = {"perechi": len(R), "cu_rezerva_disjuncta": len(R) - len(nob), "fara_rezerva": len(nob),
            "fara_rezerva_prin_strada_punte": int(via_cut), "fara_rezerva_capat_cu_o_singura_iesire_intrare": int(one_way),
            "strazi_punte": len(cut), "v2_surse": dict(src2),
            "v2_tronsoane_comune_mediana": float(np.median(shared)) if shared else None,
            "ocol_rezerva_mediana_pct": 100 * float(np.median(det)), "ocol_rezerva_p90_pct": 100 * float(np.percentile(det, 90))}
    lines = ["| Indicator | Valoare |", "|---|---|"] + [f"| {k} | {v} |" for k, v in info.items()]
    (OUT / "tables" / "backups.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return info, nob, cut


def routes_len(G, r):
    return sum(min(d.get("length", 1.0) for d in G[u][v].values()) for u, v in zip(r[:-1], r[1:]))


# ---- figuri ---------------------------------------------------------------------
def robustness_curve(df, cfg):
    steps, frac = cfg["failures"]["steps"], cfg["failures"]["max_frac"]
    x = 100 * frac * np.arange(0, steps + 1) / steps
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    ax = axes[0]
    for s, c in [("aleator", "C0"), ("tintit", "C3"), ("tintit_adaptiv", "C4")]:
        g = df[(df.scenario == s) & (df.variant == "fara_recuperare")]
        R = np.column_stack([np.full(len(g), 100.0)] + [g[f"reach_s{i}"] for i in range(1, steps + 1)])
        S = np.column_stack([np.full(len(g), 100.0)] + [g[f"conn_s{i}"] for i in range(1, steps + 1)])
        ax.plot(x, R.mean(0), color=c, lw=1.8, label=f"{SCEN_LABEL[s]}: există drum")
        ax.plot(x, S.mean(0), color=c, lw=1.2, ls="--", label=f"{SCEN_LABEL[s]}: ruta principală intactă")
        if s == "aleator":
            ax.fill_between(x, np.percentile(R, 5, 0), np.percentile(R, 95, 0), color=c, alpha=0.15, lw=0)
    ax.set_xlabel("Muchii eliminate [%]")
    ax.set_ylabel("Perechi OD [%]")
    ax.set_title("Fără recuperare: aleator vs. țintit", fontsize=10)
    ax.legend(fontsize=7)
    ax = axes[1]
    for v in cfg["variants"]:
        g = df[(df.scenario == "aleator") & (df.variant == v)]
        S = np.column_stack([np.full(len(g), 100.0)] + [g[f"conn_s{i}"] for i in range(1, steps + 1)])
        ax.plot(x, S.mean(0), color=VAR_COLOR[v], lw=1.5, label=VAR_LABEL[v])
    g = df[(df.scenario == "aleator") & (df.variant == "fara_recuperare")]
    R = np.column_stack([np.full(len(g), 100.0)] + [g[f"reach_s{i}"] for i in range(1, steps + 1)])
    ax.plot(x, R.mean(0), color="k", lw=0.8, ls=":", label="plafon: există drum")
    ax.set_xlabel("Muchii eliminate [%]")
    ax.set_title("Defecte aleatoare: perechi servite după fiecare treaptă (un ciclu)", fontsize=10)
    ax.legend(fontsize=7)
    savefig(fig, OUT / "figures" / "robustness_curve")


def traces(cfg):
    out = {}
    for s in [*GROUP, "aleator"]:
        for v in cfg["variants"]:
            m, tr = simulate(cfg, cfg["scenarios"][s], cfg["variants"][v], np.random.default_rng(cfg["experiment"]["base_seed"]),
                             cfg["experiment"]["base_seed"], record=True)
            out[(s, v)] = (m, tr)
    return out


def resilience_figures(cfg, tr):
    fig, axes = plt.subplots(1, 4, figsize=(13, 3.3), sharey=False)
    for ax, s in zip(axes, [*GROUP, "aleator"]):
        F = len(tr[(s, "fara_recuperare")][1]["trace"]) - int(cfg["recovery"]["horizon"])
        ax.axvspan(0.5, F + 0.5, color="0.9", zorder=0)
        for v in cfg["variants"]:
            t = [0] + [r["t"] for r in tr[(s, v)][1]["trace"]]
            y = [100] + [r["served_pct"] for r in tr[(s, v)][1]["trace"]]
            ax.step(t, y, where="post", color=VAR_COLOR[v], lw=1.4, label=VAR_LABEL[v])
        ax.set_title(SCEN_LABEL[s] + (f" (seed {cfg['experiment']['base_seed']})" if s == "aleator" else ""), fontsize=9)
        ax.set_xlabel("Ciclu MAPE-K")
    axes[0].set_ylabel("Perechi servite [%]")
    axes[-1].legend(fontsize=7)
    fig.suptitle("Reziliența: perechi servite în timp (gri: ciclurile în care cad muchii)", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    savefig(fig, OUT / "figures" / "resilience")


def draw_base(ax, G, ctx):
    for u, v in G.edges():
        ax.plot([G.nodes[u]["x"], G.nodes[v]["x"]], [G.nodes[u]["y"], G.nodes[v]["y"]], color="0.85", lw=0.35, zorder=1)
    for f in ctx["features"]:
        if f["properties"]["kind"] == "river":
            geoms = f["geometry"]["coordinates"] if f["geometry"]["type"] == "MultiLineString" else [f["geometry"]["coordinates"]]
            for line in geoms:
                xy = np.array(line)
                ax.plot(xy[:, 0], xy[:, 1], color="#4ea8de", lw=2.2, alpha=0.6, zorder=0)
    ax.set_aspect(1 / np.cos(np.radians(45.75)))
    ax.set_xticks([]), ax.set_yticks([])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)


def map_figures(cfg, tr):
    G = context(cfg)[0]
    ctx = json.loads(Path(cfg["data"]["group_scenarios"]).with_name("context.geojson").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.0))
    for ax, s in zip(axes, GROUP):
        st = tr[(s, "nivele_1_3")][1]["state"]
        draw_base(ax, G, ctx)
        shown = Counter()
        for od, lv in st.level.items():
            r = st.current.get(od)
            if lv in (2, 3) and r and shown[lv] < 25:
                ax.plot([G.nodes[n]["x"] for n in r], [G.nodes[n]["y"] for n in r], color="C2" if lv == 2 else "#f77f00",
                        lw=1.1, alpha=0.75, zorder=2)
                shown[lv] += 1
        for u, v, *_ in st.failed:
            ax.plot([G.nodes[u]["x"], G.nodes[v]["x"]], [G.nodes[u]["y"], G.nodes[v]["y"]], color="#d62828", lw=2.2, zorder=3)
        lost = [od for od, lv in st.level.items() if lv == -1 or not st.route_ok(st.current.get(od))]
        ax.scatter([G.nodes[o]["x"] for o, _ in lost], [G.nodes[o]["y"] for o, _ in lost], s=10, marker="x",
                   color="k", zorder=4)
        for f in ctx["features"]:
            if f["properties"]["kind"] == "hospital":
                ax.scatter(*f["geometry"]["coordinates"], marker="P", s=40, color="#e63946", edgecolor="w", zorder=5)
        m = tr[(s, "nivele_1_3")][0]
        ax.set_title(f"{SCEN_LABEL[s]}: {m['od_connected_pct']:.0f}% servite\n"
                     f"{m['backup_routes_used']} pe rezervă, {m['level3_routes']} recalculate", fontsize=9)
    for lab, kw in [("muchii căzute", dict(color="#d62828", lw=2.2)), ("rută de rezervă (nivelul 2)", dict(color="C2", lw=1.2)),
                    ("rută recalculată (nivelul 3)", dict(color="#f77f00", lw=1.2)), ("râul Bega", dict(color="#4ea8de", lw=2.2))]:
        axes[0].plot([], [], label=lab, **kw)
    axes[0].scatter([], [], marker="x", color="k", label="origine fără serviciu")
    axes[0].scatter([], [], marker="P", color="#e63946", label="spital")
    axes[0].legend(fontsize=7, loc="lower left")
    fig.tight_layout()
    savefig(fig, OUT / "figures" / "maps_group")


def levels_figure(cfg, tr):
    cats = [("0", "ruta principală", "0.75"), ("2", "rezervă (nivelul 2)", "C2"), ("3", "recalculată (nivelul 3)", "#f77f00"),
            ("x", "neservite, dar accesibile", "#e9c46a"), ("u", "fără drum în graful avariat", "#d62828")]
    rows = []
    for s in [*GROUP, "aleator"]:
        for v in ["doar_nivel2", "nivele_1_3", "nivele_1_3_v2", "recalculare_totala"]:
            m, t = tr[(s, v)]
            st, ods = t["state"], t["ods"]
            n = len(ods)
            served = {od for od in ods if st.route_ok(st.current.get(od))}
            c = Counter(str(st.level[od]) for od in served)
            unreach = round(n * (1 - m["reachable_pct"] / 100))
            rows.append({"s": s, "v": v, "0": c["0"], "2": c["2"], "3": c["3"], "u": unreach,
                         "x": n - len(served) - unreach})
    d = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(11, 3.6))
    pos, labels = [], []
    for i, r in d.iterrows():
        p = i + (i // 4) * 0.8
        pos.append(p)
        labels.append(f"{VAR_LABEL[r.v]}")
        b = 0
        for k, lab, col in cats:
            ax.bar(p, r[k], bottom=b, color=col, width=0.8, label=lab if i == 0 else None)
            b += r[k]
    for j, s in enumerate([*GROUP, "aleator"]):
        ax.text(np.mean(pos[4 * j:4 * j + 4]), 345, SCEN_LABEL[s], ha="center", fontsize=9, fontweight="bold")
    ax.set_xticks(pos, labels, rotation=30, ha="right", fontsize=7)
    ax.set_ylabel("Perechi OD (din 336)")
    ax.set_ylim(0, 365)
    ax.legend(fontsize=7, ncol=5, loc="lower center", bbox_to_anchor=(0.5, -0.45))
    ax.set_title("Cine servește perechile la sfârșitul rulării", fontsize=10)
    savefig(fig, OUT / "figures" / "levels_by_scenario")


def cost_vs_service(df, cfg):
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.4))
    for ax, s in zip(axes, ["aleator", "inundatie", "rauri"]):
        for v in cfg["variants"]:
            if v == "fara_recuperare":
                continue
            g = df[(df.scenario == s) & (df.variant == v)]
            ax.errorbar(g.ctrl_time_ms.mean(), g.od_connected_pct.mean(), xerr=g.ctrl_time_ms.std(),
                        yerr=g.od_connected_pct.std(), fmt="o", color=VAR_COLOR[v], label=VAR_LABEL[v], capsize=2)
        b = df[(df.scenario == s) & (df.variant == "fara_recuperare")].od_connected_pct.mean()
        ax.axhline(b, color="0.5", ls=":", lw=1)
        ax.text(ax.get_xlim()[0], b, " fără recuperare", va="bottom", fontsize=7, color="0.4")
        ax.set_title(SCEN_LABEL[s], fontsize=10)
        ax.set_xlabel("Timp de calcul al buclei [ms, total]")
    axes[0].set_ylabel("Perechi servite la final [%]")
    axes[0].legend(fontsize=7)
    savefig(fig, OUT / "figures" / "cost_vs_service")


def vulnerable_figure(cfg, nob, cut):
    G = context(cfg)[0]
    ctx = json.loads(Path(cfg["data"]["group_scenarios"]).with_name("context.geojson").read_text(encoding="utf-8"))
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    draw_base(ax, G, ctx)
    for e in cut:
        u, v = tuple(e)
        ax.plot([G.nodes[u]["x"], G.nodes[v]["x"]], [G.nodes[u]["y"], G.nodes[v]["y"]], color="#d62828", lw=2.5, zorder=3)
    ends = Counter()
    for o, d in nob:
        if G.out_degree(o) == 1:
            ends[o] += 1
        if G.in_degree(d) == 1:
            ends[d] += 1
    xs = [G.nodes[n]["x"] for n in ends]
    ys = [G.nodes[n]["y"] for n in ends]
    ax.scatter(xs, ys, s=[8 + 6 * c for c in ends.values()], color="#f77f00", alpha=0.8, zorder=4)
    ax.plot([], [], color="#d62828", lw=2.5, label=f"străzi-punte ({len(cut)})")
    ax.scatter([], [], color="#f77f00", label="capăt cu o singură ieșire/intrare (sens unic)")
    ax.legend(fontsize=7, loc="lower left")
    ax.set_title(f"Punctele vulnerabile: {len(nob)} perechi fără rută de rezervă disjunctă", fontsize=10)
    savefig(fig, OUT / "figures" / "vulnerable_pairs")


def timeline_figure(cfg):
    m, t = simulate(cfg, cfg["scenarios"]["inundatie"], cfg["variants"]["nivele_1_3"], np.random.default_rng(0), 0,
                    log_path="results/logs/inundatie_nivele_1_3.jsonl", record=True)
    _, t0 = simulate(cfg, cfg["scenarios"]["inundatie"], cfg["variants"]["fara_recuperare"], np.random.default_rng(0), 0,
                     record=True)
    log = read_log("results/logs/inundatie_nivele_1_3.jsonl")
    tt = [0] + [r["t"] for r in t["trace"]]
    plot_timeline(tt, [100] + [r["served_pct"] for r in t["trace"]], log, OUT / "figures" / "timeline_inundatie",
                  ylabel="Perechi servite [%]", xlabel="Ciclu MAPE-K", label="nivelurile 1–3",
                  perturbations=[(0.5, 1.5, "faza 1"), (1.5, 2.5, "faza 2"), (2.5, 3.5, "faza 3")],
                  extra_series={"fără recuperare": (tt, [100] + [r["served_pct"] for r in t0["trace"]])},
                  action_text=lambda a: f"N2:{a.get('nivel2', 0)} N3:{a.get('nivel3', 0)} X:{a.get('fara_serviciu', 0)}",
                  title="Inundația pe Bega: decizii ale controllerului")


# ---- exportul pentru vizualizare ----------------------------------------------------------
def export_viz(cfg, df, tr, info):
    G, pairs, imp, R = context(cfg)
    _, _, _, R2 = context(cfg, cfg["variants"]["nivele_1_3_v2"])
    nodes = list(G.nodes)
    ix = {n: i for i, n in enumerate(nodes)}
    edges = list(G.edges(keys=True))
    eix = {e: i for i, e in enumerate(edges)}
    lanes = {e: street_lanes(G, e[0], e[1]) for e in edges}

    def name(d):
        n = d.get("name")
        return (n[0] if isinstance(n, list) else n) or ""
    ctx = json.loads(Path(cfg["data"]["group_scenarios"]).with_name("context.geojson").read_text(encoding="utf-8"))
    for f in ctx["features"]:
        if "node" in f["properties"]:
            f["properties"]["node"] = ix[f["properties"]["node"]]
    scen = json.loads(Path(cfg["data"]["group_scenarios"]).read_text(encoding="utf-8"))
    from sada.p3.failures import group_phases
    groups = {k: [[eix[e] for e in ph] for ph in group_phases(G, scen[k])] for k in
              ["coridor_inundatie", "traversari_rau", "coridor_central"]}
    targeted = [eix[e] for e in sorted(imp, key=imp.get, reverse=True)[: int(0.1 * len(edges))]]
    net = {
        "nodes": [[round(G.nodes[n]["x"], 6), round(G.nodes[n]["y"], 6), round(G.nodes[n].get("population", 0))] for n in nodes],
        "edges": [[ix[u], ix[v], round(G[u][v][k].get("length", 0), 1), lanes[(u, v, k)], name(G[u][v][k])] for u, v, k in edges],
        "pairs": [[ix[o], ix[d], int(R[(o, d)]["priority"]),
                   [ix[n] for n in R[(o, d)]["primary"]],
                   [[ix[n] for n in a] for a in R[(o, d)]["alternatives"]],
                   [[ix[n] for n in a] for a in R2[(o, d)]["alternatives"]]] for o, d in R],
        "groups": groups, "targeted": targeted, "context": ctx,
        "params": {k: cfg["recovery"][k] for k in ("level3_budget", "edge_capacity", "horizon", "route_mode")},
        "backups": info,
    }
    vd = Path("vizualizare/data")
    vd.mkdir(parents=True, exist_ok=True)
    (vd / "network.js").write_text("window.P3_NET = " + json.dumps(net, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                   encoding="utf-8")
    # rezultatele
    mets = [m["name"] for m in cfg["figures"]["metrics"]] + ["reachable_pct"]
    summ = df.groupby(["scenario", "variant"], sort=False)[mets].agg(["mean", "std"]).reset_index()
    summ.columns = ["_".join(c).strip("_") for c in summ.columns]
    steps = cfg["failures"]["steps"]
    curves = {}
    for s in ["aleator", "tintit", "tintit_adaptiv"]:
        curves[s] = {v: [100.0] + [float(df[(df.scenario == s) & (df.variant == v)][f"conn_s{i}"].mean()) for i in range(1, steps + 1)]
                     for v in cfg["variants"]}
        curves[s]["_reach"] = [100.0] + [float(df[(df.scenario == s) & (df.variant == "fara_recuperare")][f"reach_s{i}"].mean())
                                          for i in range(1, steps + 1)]
    res = {"summary": json.loads(summ.to_json(orient="records")), "curves": curves,
           "traces": {f"{s}|{v}": [r["served_pct"] for r in t["trace"]] for (s, v), (m, t) in tr.items()},
           "labels": {"scen": SCEN_LABEL, "var": VAR_LABEL}}
    for p in ["results/ca/rezumat.json", "results/sensitivity/summary.json"]:
        if Path(p).exists():
            res[Path(p).parent.name] = json.loads(Path(p).read_text(encoding="utf-8"))
    (vd / "results.js").write_text("window.P3_RES = " + json.dumps(res, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                   encoding="utf-8")
    # automatul celular: tabelele de căutare și modelele inițiale
    from sada.p3.ca import RuleTable, TableCA, read_rle
    ca = {}
    for key, rule, pat in [("langton", "data/ca/Langtons-Loops.rule", "data/ca/Langtons-Loops.rle"),
                           ("byl", "data/ca/Byl-Loop.rule", "data/ca/Byl-Loop.rle")]:
        t = TableCA(RuleTable.from_file(rule))
        ca[key] = {"k": t.rule.n_states, "table": "".join(map(str, t.table.tolist())), "pattern": read_rle(pat).tolist()}
    (vd / "ca.js").write_text("window.P3_CA = " + json.dumps(ca, separators=(",", ":")) + ";\n", encoding="utf-8")


def main():
    cfg = load_config("config/default.yaml")
    df = pd.read_csv(OUT / "results.csv")
    setup_style()
    main_table(df, cfg)
    paired_tests(df, cfg)
    info, nob, cut = backup_table(cfg)
    print("Rezerve:", info)
    robustness_curve(df, cfg)
    tr = traces(cfg)
    resilience_figures(cfg, tr)
    map_figures(cfg, tr)
    levels_figure(cfg, tr)
    cost_vs_service(df, cfg)
    vulnerable_figure(cfg, nob, cut)
    timeline_figure(cfg)
    export_viz(cfg, df, tr, info)
    print("Figuri în results/figures/, tabele în results/tables/, date pentru vizualizare în vizualizare/data/.")


if __name__ == "__main__":
    main()
