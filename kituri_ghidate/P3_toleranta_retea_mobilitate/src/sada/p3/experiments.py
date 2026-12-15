"""O rulare a experimentului principal, apelată de scripts/run_all.py (GHID.md, pasul 8).

Cronologia unei rulări (un pas = un ciclu al buclei MAPE-K):
    t = 1 .. F         la începutul ciclului t cade faza t a defectului, apoi rulează bucla;
                       eliminarea progresivă (aleator / țintit) are F = failures.steps trepte,
                       inundația are 3 faze, celelalte scenarii în grup o singură fază;
    t = F+1 .. F+H     cicluri fără defecte noi (H = recovery.horizon), cât să se termine
                       recuperarea cu buget limitat.

Metricile (după ultimul ciclu, dacă nu se spune altfel):
    od_connected_pct        perechile servite: ruta curentă e intactă [%]
    priority_connected_pct  la fel, doar perechile prioritare [%]
    reachable_pct           perechile între care mai există un drum în graful avariat [%];
                            plafonul oricărei metode de recuperare
    cost_increase_pct       creșterea medie a costului rutei curente față de drumul minim
                            din graful intact, doar pe perechile servite [%]
    backup_routes_used      perechile servite de o rută de rezervă (nivelul 2)
    level3_routes           perechile servite de o rută recalculată (nivelul 3)
    recovery_steps          ciclurile de la ultima fază a defectului până când mulțimea
                            perechilor servite nu se mai schimbă (1 = rezolvat în ciclul
                            defectului); nedefinit pentru varianta fără recuperare
    resilience_loss         media pe toate ciclurile a procentului de perechi neservite
                            („triunghiul rezilienței”, Bruneau et al. 2003) [%]
    ctrl_time_ms            timpul de calcul al buclei, însumat pe toate ciclurile
    conn_s{i}, reach_s{i}   servite / accesibile după treapta i (eliminare progresivă)
"""
from __future__ import annotations

import json
import time
from functools import lru_cache
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

from . import failures, routes
from .graph_io import load_graph, node_key
from .od import load_pairs
from .recovery import HierarchicalRecovery, NetworkState

_REACH_CACHE: dict = {}
_SCHED_CACHE: dict = {}


@lru_cache(maxsize=4)
def _base(graph_path: str, od_path: str, weight: str, imp_path: str | None, imp_k):
    G = load_graph(graph_path)
    pairs = load_pairs(od_path)
    if imp_path and Path(imp_path).exists():
        df = pd.read_csv(imp_path)
        imp = {}
        for r in df.itertuples(index=False):
            u, v = node_key(G, r.u), node_key(G, r.v)
            if u is not None and v is not None and G.has_edge(u, v):
                imp[(u, v, int(r.key))] = float(r.importance)
    else:
        imp = failures.edge_importance(G, k=imp_k, weight=weight)
    return G, pairs, imp


@lru_cache(maxsize=8)
def _routes(graph_path, od_path, weight, imp_path, imp_k, n_backups, mode, suurballe, partial):
    G, pairs, _ = _base(graph_path, od_path, weight, imp_path, imp_k)
    return routes.precompute(G, pairs, weight=weight, n_backups=n_backups, mode=mode, suurballe=suurballe,
                             partial=partial)


def context(cfg: dict, variant: dict | None = None):
    """Graful, perechile, importanța și rutele precalculate (citite o singură dată pe proces)."""
    variant = variant or {}
    d, f = cfg["data"], cfg["failures"]
    key = (d["graph"], d["od_pairs"], cfg["od"]["weight"], d.get("importance"), f.get("importance_k"))
    G, pairs, imp = _base(*key)
    rc = cfg.get("recovery", {})
    R = _routes(*key, int(variant.get("n_backups", rc.get("n_backups", 1))), rc.get("route_mode", "street"),
                bool(variant.get("suurballe", False)), bool(variant.get("partial", False)))
    return G, pairs, imp, R


def failure_schedule(cfg, scenario, G, imp, rng, seed) -> list[list]:
    """Fazele defectului, câte una pe ciclu."""
    f = cfg["failures"]
    kind = scenario["failure"]
    if kind == "group":
        key = ("group", scenario["group"])
        if key not in _SCHED_CACHE:
            scen = json.loads(Path(cfg["data"]["group_scenarios"]).read_text(encoding="utf-8"))
            _SCHED_CACHE[key] = failures.group_phases(G, scen[scenario["group"]])
        return _SCHED_CACHE[key]
    frac = float(scenario.get("frac", f["max_frac"]))
    if kind == "random":
        edges = failures.random_failures(G, frac, rng)
    elif kind == "targeted":
        rec = bool(scenario.get("recompute", f.get("recompute_importance", False)))
        key = ("targeted", frac, rec)
        if key not in _SCHED_CACHE:
            every = max(1, int(round(frac * G.number_of_edges() / f["steps"])))
            _SCHED_CACHE[key] = failures.targeted_failures(G, frac, imp, recompute=rec, k=f.get("recompute_k", 200),
                                                           every=every, weight=cfg["od"]["weight"])
        edges = _SCHED_CACHE[key]
    else:
        raise ValueError(f"tip de defect necunoscut: {kind}")
    return [list(map(tuple, ch)) for ch in np.array_split(np.array(edges, dtype=object), f["steps"])]


def reachable_mask(state: NetworkState, ods: list) -> np.ndarray:
    """Pentru fiecare pereche: există un drum în graful avariat? (BFS pe origine)."""
    H = state.view()
    out, reach = np.zeros(len(ods), bool), {}
    for i, (o, d) in enumerate(ods):
        if o not in reach:
            reach[o] = nx.descendants(H, o)
        out[i] = d in reach[o]
    return out


def simulate(cfg: dict, scenario: dict, variant: dict, rng, seed: int = 0, log_path=None,
             record: bool = False):
    """O rulare completă. Întoarce (metrici, urmă); urma (cu record=True) are starea pe cicluri,
    pentru figuri și vizualizare."""
    G, pairs, imp, R = context(cfg, variant)
    state = NetworkState(G, pairs, R)
    ods = list(R)
    prio = np.array([R[od]["priority"] for od in ods])
    base = np.array([routes.route_cost(G, R[od]["primary"], cfg["od"]["weight"]) for od in ods])
    phases = failure_schedule(cfg, scenario, G, imp, rng, seed)
    levels = variant.get("levels", "all")
    ctrl = None if levels == "none" else HierarchicalRecovery(cfg, log_path=log_path, levels=levels, importance=imp)
    horizon = int(cfg.get("recovery", {}).get("horizon", 10))
    F = len(phases)
    served_t, prio_t, trace, out = [], [], [], {}
    ctrl_time = 0.0
    for t in range(1, F + horizon + 1):
        if t <= F:
            state.fail(phases[t - 1])
        if ctrl is not None:
            t0 = time.perf_counter()
            ctrl.step(state, t)
            ctrl_time += time.perf_counter() - t0
        else:
            state.new_failures.clear()
        served = np.array([state.route_ok(state.current[od]) for od in ods])
        served_t.append(100 * served.mean())
        prio_t.append(100 * served[prio].mean() if prio.any() else np.nan)
        if t <= F:
            rkey = (scenario.get("failure"), scenario.get("group"), scenario.get("frac"),
                    scenario.get("recompute"), seed if scenario["failure"] == "random" else 0, t)
            if rkey not in _REACH_CACHE:
                _REACH_CACHE[rkey] = 100 * reachable_mask(state, ods).mean()
            if F > 1:
                out[f"conn_s{t}"] = served_t[-1]
                out[f"reach_s{t}"] = _REACH_CACHE[rkey]
        if record:
            trace.append({"t": t, "failed": len(state.failed), "served_pct": served_t[-1],
                          "priority_pct": prio_t[-1],
                          "levels": {str(k): int(v) for k, v in pd.Series(list(state.level.values())).value_counts().items()}})
    final = served_t[-1]
    if ctrl is None:
        rec_steps = np.nan
    else:
        after = served_t[F - 1:]
        rec_steps = next(i + 1 for i, v in enumerate(after) if np.isclose(v, final))
    lv = np.array([state.level[od] for od in ods])
    served = np.array([state.route_ok(state.current[od]) for od in ods])
    cost = np.array([routes.route_cost(G, state.current[od], cfg["od"]["weight"], state.failed) if s else np.inf
                     for od, s in zip(ods, served)])
    # încărcarea suplimentară (perechi deviate pe bandă) pe cea mai solicitată stradă
    from collections import Counter
    from .recovery import street_lanes
    extra = Counter()
    for od, s in zip(ods, served):
        if s and state.level[od] in (2, 3):
            own = set(zip(R[od]["primary"][:-1], R[od]["primary"][1:]))
            extra.update(e for e in zip(state.current[od][:-1], state.current[od][1:]) if e not in own)
    max_load = max((n / street_lanes(G, u, v) for (u, v), n in extra.items()), default=0.0)
    out.update({
        "od_connected_pct": final,
        "priority_connected_pct": prio_t[-1],
        "reachable_pct": _REACH_CACHE[rkey],
        "cost_increase_pct": 100 * float(np.mean(cost[served] / base[served] - 1)) if served.any() else np.nan,
        "backup_routes_used": int(((lv == 2) & served).sum()),
        "level3_routes": int(((lv == 3) & served).sum()),
        "recovery_steps": rec_steps,
        "resilience_loss": float(np.mean(100 - np.array(served_t))),
        "ctrl_time_ms": 1000 * ctrl_time,
        "max_load_per_lane": float(max_load),
        "detect_checks": ctrl.k.state["detect_checks"] if ctrl else 0,
        "failed_edges": len(state.failed),
    })
    return out, {"trace": trace, "state": state, "ods": ods, "controller": ctrl}


def run_one(scenario: dict, variant: dict, rng, seed: int) -> dict:
    return simulate(scenario["_cfg"], scenario, variant, rng, seed)[0]
