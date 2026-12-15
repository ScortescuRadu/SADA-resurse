"""O rulare a experimentului principal, apelată de scripts/run_all.py (GHID.md, pasul 7).

Variante (config `variants`, cheia `method`):
  ga        algoritmul genetic, cu răspunsul `response` (none = fără adaptare, hypermutation,
            immigrants, restart, archive, full_restart) și tratarea constrângerii `constraint`
            (repair = reparare lamarckiană, penalty = penalizare);
  greedy    strategia lacomă, RECALCULATĂ la fiecare stare a problemei (o vede imediat, ca un
            planificator care refă calculul la fiecare schimbare cunoscută);
  random    căutarea aleatoare, repornită la fiecare stare, cu ACELAȘI număr de evaluări pe
            stare ca algoritmul genetic static (pop_size × generațiile stării).
Greedy și random primesc deci un avantaj: știu când se schimbă problema. GA nu știe.

Metrici:
  final_ratio        cea mai bună soluție fezabilă la final / optimul stării finale
  recovery_gen_mean  media, pe schimbări, a generațiilor până la 95% din noul optim
                     (o schimbare nerecuperată până la următoarea primește lungimea intervalului)
  recovery99_gen_mean  la fel, până la 99% din noul optim (pragul de 95% e atins aproape imediat cu reparare)
  recovered_pct      ponderea schimbărilor recuperate la 95% înainte de următoarea
  offline_error      media, pe toate generațiile, a (optim curent − cel mai bun fezabil) / optim curent
                     [%] (Branke, 2002): integrează și căderea, și revenirea
  detection_delay    generațiile de la schimbare până la detecție (doar GA cu controller)
  false_alarms       detecții fără o schimbare reală în generația aceea
  evaluations        evaluările funcției obiectiv, inclusiv santinelele
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .baselines import greedy
from .controller import DynamicGAController
from .dynamic import ChangeSchedule
from .exact import solve
from .ga import DynamicGA
from .problem import Problem

_OPT_CACHE: dict = {}


def optima_for(scenario: dict) -> list[dict]:
    """Optimul fiecărei stări (din fișierul scenariului sau calculat și ținut în memorie)."""
    f = scenario.get("optima")
    if f and Path(f).exists():
        return json.loads(Path(f).read_text(encoding="utf-8"))["states"]
    key = (scenario["instance"], scenario.get("changes"))
    if key not in _OPT_CACHE:
        p = Problem.from_json(scenario["instance"])
        sched = ChangeSchedule.from_json(scenario["changes"]) if scenario.get("changes") else ChangeSchedule([])
        states = [{"from_generation": 0, "optimum": solve(p)[1]}]
        for c in sched.changes:
            p.apply_change(c)
            states.append({"from_generation": c["generation"], "optimum": solve(p)[1]})
        _OPT_CACHE[key] = states
    return _OPT_CACHE[key]


def optimum_at(states, g):
    return [s["optimum"] for s in states if s["from_generation"] <= g][-1]


def summarize_history(history, states, n_gen):
    change_gens = [s["from_generation"] for s in states[1:]]
    opts = [s["optimum"] for s in states[1:]]
    rec = recovery_generations(history, change_gens, opts)
    rec99 = recovery_generations(history, change_gens, opts, threshold=0.99)
    bounds = change_gens[1:] + [n_gen]
    rec_filled = [r if not math.isnan(r) else (b - g0) for r, g0, b in zip(rec, change_gens, bounds)]
    rec99_filled = [r if not math.isnan(r) else (b - g0) for r, g0, b in zip(rec99, change_gens, bounds)]
    err = []
    for h in history:
        opt = optimum_at(states, h["generation"])
        val = h["best_objective"] if h["best_feasible"] else 0.0
        err.append(max(0.0, (opt - val) / opt))
    last = history[-1]
    return {"final_ratio": (last["best_objective"] if last["best_feasible"] else 0.0) / states[-1]["optimum"],
            "recovery_gen_mean": float(np.mean(rec_filled)) if rec_filled else 0.0,
            "recovery99_gen_mean": float(np.mean(rec99_filled)) if rec99_filled else 0.0,
            "recovered_pct": 100 * float(np.mean([not math.isnan(r) for r in rec])) if rec else 100.0,
            "offline_error": 100 * float(np.mean(err))}


def run_ga(scenario, variant, cfg, rng, log_path=None):
    problem = Problem.from_json(scenario["instance"])
    sched = ChangeSchedule.from_json(scenario["changes"]) if scenario.get("changes") else None
    gcfg = {**cfg["ga"], **variant.get("ga", {})}
    if variant.get("constraint"):
        gcfg["constraint"] = variant["constraint"]
    ga = DynamicGA(problem, gcfg, rng)
    resp = variant.get("response", "none")
    ctrl = None if resp == "none" else DynamicGAController({**cfg["controller"], "response": resp}, log_path=log_path)
    history = ga.run(int(gcfg["generations"]), sched, ctrl)
    return ga, ctrl, history


def run_baseline(scenario, variant, cfg, rng):
    """greedy / random pe fiecare stare a problemei; întoarce un istoric pe generații comparabil."""
    problem = Problem.from_json(scenario["instance"])
    sched = ChangeSchedule.from_json(scenario["changes"]) if scenario.get("changes") else ChangeSchedule([])
    n_gen, pop = int(cfg["ga"]["generations"]), int(cfg["ga"]["pop_size"])
    starts = [0] + sched.generations
    ends = sched.generations + [n_gen]
    history, evals = [], 0
    for k, (g0, g1) in enumerate(zip(starts, ends)):
        if k:
            for c in sched.changes:
                if c["generation"] == g0:
                    problem.apply_change(c)
        if variant["method"] == "greedy":
            x, v, e = greedy(problem)
            evals += e
            for g in range(g0, g1):
                history.append({"generation": g, "best_objective": v, "best_feasible": problem.is_feasible(x),
                                "evaluations": evals})
            continue
        best = -np.inf
        q = min(0.6, problem.budget / max(problem.cost[problem.available].sum(), 1e-12)) if problem.kind == "binary" else None
        for g in range(g0, g1):
            if problem.kind == "binary":
                X = (rng.random((pop, problem.n)) < q).astype(int) & problem.available.astype(int)
            else:
                lo = np.where(problem.available, problem.lower, 0)
                hi = np.where(problem.available, problem.upper, 0)
                X = np.clip(np.floor(lo + rng.dirichlet(np.ones(problem.n), pop) * (problem.budget - lo.sum())), lo, hi).astype(int)
            for x in X:
                if problem.is_feasible(x):
                    best = max(best, problem.objective(x))
            evals += pop
            history.append({"generation": g, "best_objective": best if np.isfinite(best) else 0.0,
                            "best_feasible": bool(np.isfinite(best)), "evaluations": evals})
    return history, evals


def run_one(scenario: dict, variant: dict, rng, seed: int) -> dict:
    cfg = scenario["_cfg"]
    states = optima_for(scenario)
    n_gen = int(cfg["ga"]["generations"])
    if variant["method"] in ("greedy", "random"):
        history, evals = run_baseline(scenario, variant, cfg, rng)
        out = summarize_history(history, states, n_gen)
        out.update(evaluations=evals, detection_delay=np.nan, false_alarms=0)
        return out
    ga, ctrl, history = run_ga(scenario, variant, cfg, rng)
    out = summarize_history(history, states, n_gen)
    change_gens = [s["from_generation"] for s in states[1:]]
    if ctrl is not None:
        det = ctrl.k.state["detections"]
        delays = []
        for g0 in change_gens:
            after = [d for d in det if d >= g0]
            delays.append(after[0] - g0 if after else np.nan)
        out["detection_delay"] = float(np.nanmean(delays)) if not all(np.isnan(delays)) else np.nan
        out["false_alarms"] = sum(1 for d in det if d not in change_gens)
    else:
        out["detection_delay"], out["false_alarms"] = np.nan, 0
    out["evaluations"] = ga.evaluations
    return out


def recovery_generations(history: list[dict], change_gens: list[int], optimum_after: list[float],
                         threshold: float = 0.95) -> list[float]:
    """Pentru fiecare schimbare: câte generații trec până când cel mai bun individ
    FEZABIL ajunge la `threshold` din noul optim (nan dacă nu ajunge înainte de
    schimbarea următoare). Gata de folosit."""
    out = []
    bounds = list(change_gens[1:]) + [math.inf]
    for g0, g_end, opt in zip(change_gens, bounds, optimum_after):
        rec = math.nan
        for h in history:
            if g0 <= h["generation"] < g_end and h["best_feasible"] and h["best_objective"] >= threshold * opt:
                rec = h["generation"] - g0
                break
        out.append(rec)
    return out
