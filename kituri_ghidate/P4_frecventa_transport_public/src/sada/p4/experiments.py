"""O rulare a experimentului principal, apelată de scripts/run_all.py (GHID.md, pașii 7–8).

Cronologia: 8 ferestre de 15 minute între 07:00 și 09:00. În fereastra w:
  1. se aplică perturbările active (închiderea unei linii, creșterea cererii într-o zonă);
  2. pasagerii ferestrei se realizează: Poisson în jurul cererii din model (seed-ul rulării);
  3. se calculează metricile ferestrei cu cursele alese la sfârșitul ferestrei w−1;
  4. controllerul vede încărcările din w și alege cursele pentru w+1.
Controllerul nu știe dinainte de perturbări; le vede doar prin încărcări.

Metrici (pe toată fereastra 07:00–09:00):
  overcrowded_trip_pct  cursele cu încărcare peste 100% [%]: încărcarea unei curse e lognormală în
                        jurul mediei ferestrei (CV `load_cv`), deci se numără fracția așteptată
  crowded_pax_pct       pasagerii peste capacitate (rămași în stație sau înghesuiți) [% din pasageri]
  mean_wait_min         timpul mediu de așteptare (jumătate din interval), ponderat cu pasagerii
  vehicle_hours         orele-vehicul consumate (cel mult cât S0)
  coverage_pct          populația la ≤ 400 m de o stație cu interval ≤ 20 min (media pe ferestre)
  weak_coverage_pct     la fel, doar în cartierele cu acces slab
  decisions             în câte ferestre a schimbat controllerul ceva (intrările din jurnal)
  decision_ms           timpul de calcul pe decizie al controllerului
"""
from __future__ import annotations

import copy
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from sada.mapek import FixedController

from .controller import GAController, SimpleRuleController
from .coverage import covered_mask, well_served_stops
from .ga_alloc import lognormal_excess
from .system import TransitSystem

N_WINDOWS = 8


def _t2w(t: str) -> int:
    """'07:45:00' -> fereastra 3 (de la 07:00)."""
    h, m, *_ = (int(x) for x in t.split(":"))
    return (60 * h + m - 7 * 60) // 15


@lru_cache(maxsize=2)
def _static(cfg_key: str):
    import yaml
    cfg = yaml.safe_load(cfg_key)
    base = TransitSystem.from_files(cfg)
    sr = pd.read_csv(cfg["data"]["stop_routes"], dtype={"stop_id": str})
    grid = pd.read_csv(cfg["data"]["population"])
    weak = set()
    if Path(cfg["data"]["weak_zones"]).exists():
        import geopandas as gpd
        weak = set(gpd.read_file(cfg["data"]["weak_zones"])["zone"])
    grid["weak"] = grid["zone"].isin(weak) if "zone" in grid else False
    return base, sr, grid


def context(cfg):
    import yaml
    key = yaml.safe_dump({k: cfg[k] for k in ("data", "gtfs", "controller")}, sort_keys=True)
    return _static(key)


def substitutes(sr: pd.DataFrame, closed: str, routes: list) -> dict:
    """Unde merg pasagerii liniei închise: pe liniile alese cu stații comune (după numele
    stației), proporțional cu numărul de stații comune. Partea din stațiile fără nicio
    alternativă se pierde (pasagerii merg pe jos sau renunță)."""
    names = sr.groupby("route_id")["stop_name"].apply(set)
    own = names.get(closed, set())
    shared = {r: len(own & names.get(r, set())) for r in routes if r != closed}
    shared = {r: v for r, v in shared.items() if v > 0}
    covered = len(own & set().union(*(names.get(r, set()) for r in shared))) / max(len(own), 1)
    tot = sum(shared.values())
    return {r: covered * v / tot for r, v in shared.items()} if tot else {}


def zone_routes(cfg, sr: pd.DataFrame, zone: str, routes: list) -> list:
    """Liniile alese care au cel puțin o stație în zonă."""
    import geopandas as gpd
    z = gpd.read_file(cfg["data"]["zones"]).to_crs(3844)
    poly = z.loc[z["zone"] == zone, "geometry"]
    if poly.empty:
        raise ValueError(f"Zona {zone!r} nu e în {cfg['data']['zones']}")
    pts = gpd.GeoSeries(gpd.points_from_xy(sr.x_m, sr.y_m), crs=3844)
    inside = pts.within(poly.iloc[0]).to_numpy()
    return sorted(set(sr.loc[inside, "route_id"]) & set(routes))


def make_controller(variant: dict, cfg: dict, rng, history, log_path=None):
    kind = variant.get("controller", "fixed")
    c = {**cfg["controller"], **cfg.get("allocation", {}), "ga": cfg.get("ga", {}), **variant.get("params", {})}
    if kind == "fixed":
        return FixedController()
    if kind == "rule":
        return SimpleRuleController(c, log_path=log_path, rng=rng)
    if kind == "ga":
        return GAController(c, log_path=log_path, rng=rng, history=history)
    raise ValueError(f"controller necunoscut: {kind}")


def simulate(cfg: dict, scenario: dict, variant: dict, rng, seed: int = 0, log_path=None, record: bool = False):
    base, sr, grid = context(cfg)
    s = copy.deepcopy(base)
    c = cfg["controller"]
    history = dict(base.demand)                     # profilul mediu (K pentru prognoză)
    sim = cfg.get("simulation", {})
    # cererea realizată: Poisson în jurul modelului (variabilitatea zilnică)
    demand = {k: float(rng.poisson(v)) if sim.get("poisson", True) else v for k, v in base.demand.items()}
    events = []
    if "line_closure" in scenario:
        lc = scenario["line_closure"]
        w0 = _t2w(lc["from"])
        sub = substitutes(sr, lc["route"], s.routes)
        for w in range(w0, N_WINDOWS):
            moved = demand.get((lc["route"], w), 0.0)
            for r, share in sub.items():
                demand[(r, w)] = demand.get((r, w), 0.0) + share * moved
        events.append((w0, "close", lc["route"], lc.get("release_vehicles", True)))
    if "demand_increase" in scenario:
        di = scenario["demand_increase"]
        w0 = _t2w(di["from"])
        lines = zone_routes(cfg, sr, di["zone"], s.routes)
        for w in range(w0, N_WINDOWS):
            for r in lines:
                demand[(r, w)] = demand.get((r, w), 0.0) * di["factor"]
    s.demand = demand
    ctrl = make_controller(variant, cfg, rng, history, log_path)
    cv = cfg.get("allocation", {}).get("load_cv", 0.25)
    rows, trace = [], []
    t_ctrl = 0.0
    pop = grid["population"].to_numpy(float)
    weak = grid["weak"].to_numpy(bool)
    for w in range(N_WINDOWS):
        s.window = w
        for (w0, kind, r, rel) in events:
            if w == w0 and kind == "close":
                s.close_route(r, release_vehicles=rel)
        # metricile ferestrei
        open_ = [r for r in s.routes if r not in s.closed]
        pax = np.array([s.passengers(r) for r in open_])
        trips = np.array([s.trips[r] for r in open_])
        cap = np.array([s.capacity[r] for r in open_])
        mean_load = np.where(trips > 0, pax / np.maximum(trips, 1e-12), 0)
        exc, p_over = lognormal_excess(np.maximum(mean_load, 1e-9), cap, cv)
        hw = c["window_min"] / np.maximum(trips, 1e-12)
        ok = well_served_stops(sr, {r: (c["window_min"] / s.trips[r] if s.trips[r] > 0 else np.inf) for r in s.routes},
                               c["coverage_headway_min"], closed=s.closed)
        cov = covered_mask(grid, ok, c["coverage_radius_m"])
        rows.append({"w": w, "pax": pax.sum(), "trips": trips.sum(), "over_trips": float((trips * p_over).sum()),
                     "crowd_pax": float((trips * exc).sum()), "wait_pax_min": float((pax * hw / 2).sum()),
                     "vh": s.used_vehicle_hours(), "cov": pop[cov].sum() / pop.sum(),
                     "weak_cov": pop[cov & weak].sum() / pop[weak].sum() if weak.any() else np.nan})
        if record:
            trace.append({"w": w, "trips": {r: s.trips[r] for r in s.routes}, "pax": dict(zip(open_, pax.tolist())),
                          "load": {r: (p / (t * k) if t > 0 else None) for r, p, t, k in zip(open_, pax, trips, cap)},
                          "closed": sorted(s.closed)})
        if w < N_WINDOWS - 1:
            t0 = time.perf_counter()
            ctrl.step(s, w)
            t_ctrl += time.perf_counter() - t0
    df = pd.DataFrame(rows)
    n_dec = max(1, N_WINDOWS - 1)
    out = {
        "overcrowded_trip_pct": 100 * df.over_trips.sum() / df.trips.sum(),
        "crowded_pax_pct": 100 * df.crowd_pax.sum() / df.pax.sum(),
        "mean_wait_min": df.wait_pax_min.sum() / df.pax.sum(),
        "vehicle_hours": df.vh.sum(),
        "coverage_pct": 100 * df["cov"].mean(),
        "weak_coverage_pct": 100 * df.weak_cov.mean(),
        "decisions": len(ctrl.k.history) if hasattr(ctrl, "k") else 0,
        "decision_ms": 1000 * t_ctrl / n_dec,
        "passengers": df.pax.sum(),
    }
    return out, {"windows": df, "trace": trace, "system": s, "controller": ctrl}


def run_one(scenario: dict, variant: dict, rng, seed: int) -> dict:
    return simulate(scenario["_cfg"], scenario, variant, rng, seed)[0]
