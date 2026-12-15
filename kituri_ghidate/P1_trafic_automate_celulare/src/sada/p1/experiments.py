"""O rulare a experimentului principal. Apelată de scripts/run_all.py
pentru fiecare scenariu × variantă × seed din config/default.yaml (GHID.md, pasul 8).

Perturbările suportate (în scenariu):
  incident: {lane, position_m, start_s, duration_s}      o celulă blocată pe o bandă
  surge:    {start_s, duration_s, inflow_veh_h}          o creștere bruscă a cererii

Metricile se calculează doar după perioada de încălzire (model.warmup_s):
  travel_time_mean [s], throughput [veh/h], recovery_time [s] (nan fără perturbare),
  plus wait_mean [s] (așteptarea la intrare), queue_max [veh], n_decisions.
"""
from __future__ import annotations

import numpy as np

from sada.mapek import FixedController

from .controller import TrafficController
from .corridor import Corridor

RECOVERY_FRACTION = 0.9     # revenire = viteza ajunge la 90% din media dinainte de perturbare


def make_controller(cfg: dict, variant: dict, corridor: Corridor, log_path=None, log_every_step=False):
    if variant.get("controller") == "adaptive":
        ccfg = {**cfg["controller"], **(variant.get("controller_cfg") or {})}
        return TrafficController(ccfg, log_path=log_path, log_every_step=log_every_step)
    for s in range(corridor.n_segments):
        corridor.set_rule(s, variant.get("rule", "nasch"))
    return FixedController()


def perturbation(scenario: dict):
    """(început, sfârșit) al perturbării, sau None."""
    p = scenario.get("incident") or scenario.get("surge")
    return (p["start_s"], p["start_s"] + p["duration_s"]) if p else None


def affected_segments(scenario: dict, corridor: Corridor):
    """Tronsoanele pe care se măsoară revenirea: tronsonul incidentului și cel din amonte
    (coada se formează în spatele incidentului); la creșterea cererii, tot coridorul."""
    inc = scenario.get("incident")
    if inc:
        s = int(corridor.seg_of_cell[min(int(inc["position_m"] / corridor.cell_m), corridor.cells - 1)])
        return list(range(max(0, s - 1), s + 1))
    return list(range(corridor.n_segments))


def recovery_time(t, v, t0, t1, window_steps, frac=RECOVERY_FRACTION, warmup_s=0.0):
    """De la sfârșitul perturbării (t1) până când media mobilă a vitezei (pe o fereastră)
    revine la `frac` din media dinainte de perturbare și rămâne acolo cel puțin o fereastră.
    Dacă nu revine până la sfârșitul simulării, întoarce timpul rămas (cenzurat)."""
    t, v = np.asarray(t, float), np.asarray(v, float)
    before = v[(t >= warmup_s) & (t < t0)]
    if len(before) == 0:
        return float("nan")
    target = frac * before.mean()
    kernel = np.ones(window_steps) / window_steps
    smooth = np.convolve(v, kernel, mode="full")[: len(v)]   # media pe fereastra care se termină la t
    ok = smooth >= target
    idx = np.flatnonzero(t >= t1)
    for i in idx:
        j = i + window_steps
        if j >= len(t):
            break
        if ok[i:j + 1].all():
            return float(t[i] - t1)
    return float(t[-1] - t1)


def simulate(scenario: dict, variant: dict, rng, cfg: dict | None = None, log_path=None,
             record=False, record_every=1, log_every_step=False):
    """Simulează o rulare. Cu record=True întoarce și seriile în timp (pentru figuri)."""
    cfg = cfg or scenario["_cfg"]
    m = cfg["model"]
    dt = m["dt_s"]
    corridor = Corridor(cfg, scenario["inflow_veh_h"], rng)
    ctrl = make_controller(cfg, variant, corridor, log_path=log_path, log_every_step=log_every_step)
    inc, surge = scenario.get("incident"), scenario.get("surge")
    inc_cell = int(inc["position_m"] / m["cell_m"]) if inc else None
    window_steps = max(1, int(round(cfg["controller"]["window_s"] / dt)))
    total_steps = int(round(m["duration_s"] / dt))
    segs = affected_segments(scenario, corridor)

    t_series, v_aff = [], []
    rec = {"t": [], "speed": [], "density": [], "rules": [], "vmax": [], "queue": [], "grid": []}
    for step in range(total_steps):
        t = step * dt
        if inc:
            active = inc["start_s"] <= t < inc["start_s"] + inc["duration_s"]
            corridor.block(inc["lane"], inc_cell, active)
        if surge:
            on = surge["start_s"] <= t < surge["start_s"] + surge["duration_s"]
            corridor.set_inflow(surge["inflow_veh_h"] if on else scenario["inflow_veh_h"])
        corridor.step()
        speed, cnt = corridor.instant_segment_speed()
        w = cnt[segs]
        v_aff.append(float((speed[segs] * w).sum() / w.sum()) if w.sum() else float(speed[segs].mean()))
        t_series.append(t + dt)
        if step > 0 and step % window_steps == 0:
            ctrl.step(corridor, t + dt)
        if record and step % record_every == 0:
            meas = corridor.segment_measurements()
            rec["t"].append(t + dt)
            rec["speed"].append(np.asarray(meas["speed_km_h"], float))
            rec["density"].append(np.asarray(meas["density_veh_km"], float))
            rec["rules"].append(list(corridor.segment_rule))
            rec["vmax"].append(list(corridor.segment_vmax))
            rec["queue"].append(corridor.queue_length)
            if record == "grid":
                rec["grid"].append(corridor.occupancy())

    metrics = compute_metrics(corridor, ctrl, scenario, cfg, t_series, v_aff, window_steps)
    if record:
        rec["v_affected"] = (t_series, v_aff)
        return metrics, rec, corridor, ctrl
    return metrics


def compute_metrics(corridor, ctrl, scenario, cfg, t_series, v_aff, window_steps) -> dict:
    m = cfg["model"]
    warm = m["warmup_s"]
    span_h = (m["duration_s"] - warm) / 3600.0
    ex = np.asarray(corridor.exit_times)
    tt = np.asarray(corridor.travel_times)
    sel = ex > warm
    ent = np.asarray(corridor.entry_times)
    wt = np.asarray(corridor.wait_times)
    wsel = ent > warm
    pert = perturbation(scenario)
    rec = (recovery_time(t_series, v_aff, pert[0], pert[1], window_steps, warmup_s=warm)
           if pert else float("nan"))
    return {
        "travel_time_mean": float(tt[sel].mean()) if sel.any() else float("nan"),
        "throughput": float(sel.sum() / span_h),
        "recovery_time": rec,
        "wait_mean": float(wt[wsel].mean()) if wsel.any() else 0.0,
        "queue_end": int(corridor.queue_length),
        "n_decisions": len(ctrl.k.history),
    }


def run_one(scenario: dict, variant: dict, rng, seed: int) -> dict:
    return simulate(scenario, variant, rng)
