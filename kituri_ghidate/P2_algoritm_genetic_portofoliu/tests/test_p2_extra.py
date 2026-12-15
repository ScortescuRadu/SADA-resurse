"""Teste pentru implementare: repararea, penalizarea, operatorii, detecția, răspunsurile, arhiva,
optimul exact (MILP, programare dinamică, interacțiuni), frontul Pareto, experimentul.
Rulare: pytest -q tests/test_p2_extra.py"""
import itertools
import json
from pathlib import Path

import numpy as np
import pytest

from sada.p2.dynamic import ChangeSchedule
from sada.p2.exact import solve_exact, solve_integer_dp, solve_milp
from sada.p2.problem import Problem

ROOT = Path(__file__).resolve().parents[1]
GA = {"pop_size": 40, "tournament_k": 3, "p_crossover": 0.9, "p_mut": None, "elitism": 2}
CTRL = {"n_sentinels": 5, "stagnation_generations": 30, "hypermutation_factor": 5, "hypermutation_generations": 10,
        "immigrants_frac": 0.2, "restart_frac": 0.5, "archive_size": 6, "archive_reinsert": 4}


def make(tmp_path, n=12, seed=0, interactions=False, requires=False):
    rng = np.random.default_rng(seed)
    items = [{"id": f"S{i}", "cost": float(c), "benefit": float(b), "equity": float(e)}
             for i, (c, b, e) in enumerate(zip(rng.integers(10, 100, n), rng.integers(5, 80, n), rng.integers(0, 20, n)))]
    if requires:
        items[3]["requires"] = "S2"
    d = {"name": "t", "kind": "binary", "budget": 0.4 * sum(i["cost"] for i in items), "items": items}
    if interactions:
        d["interactions"] = [{"i": f"S{a}", "j": f"S{b}", "benefit": float(rng.uniform(0, 15)),
                              "equity": float(rng.uniform(0, 5))} for a in range(n) for b in range(a + 1, n)
                             if rng.random() < 0.2]
    path = tmp_path / f"p{seed}{interactions}{requires}.json"
    path.write_text(json.dumps(d))
    return Problem.from_json(path)


def brute(p):
    best = -np.inf
    for bits in itertools.product([0, 1], repeat=p.n):
        x = np.array(bits)
        if p.is_feasible(x):
            best = max(best, p.objective(x))
    return best


# ---- exact ---------------------------------------------------------------------------------
@pytest.mark.parametrize("inter,req", [(False, False), (True, False), (False, True), (True, True)])
def test_milp_and_enumeration_match_brute_force(tmp_path, inter, req):
    p = make(tmp_path, n=11, interactions=inter, requires=req)
    for ch in [None, {"type": "budget_scale", "factor": 0.7}, {"type": "remove_item", "id": "S1"},
               {"type": "weights", "w_benefit": 0.5, "w_equity": 0.5}]:
        if ch:
            p.apply_change(ch)
        b = brute(p)
        xm, vm = solve_milp(p)
        xe, ve = solve_exact(p)
        assert p.is_feasible(xm) and np.isclose(vm, b) and np.isclose(ve, b)


def test_integer_dp_matches_brute_force():
    p = Problem.from_json(ROOT / "data/dev/dev_B_12.json")
    p.ids, p.benefit, p.equity = p.ids[:4], p.benefit[:4], p.equity[:4]
    p.lower, p.upper, p.saturation, p.available = p.lower[:4], p.lower[:4] + 6, p.saturation[:4], p.available[:4]
    p.budget = int(p.lower.sum() + 12)
    best = max(p.objective(np.array(x)) for x in itertools.product(*(range(l, u + 1) for l, u in zip(p.lower, p.upper)))
               if p.is_feasible(np.array(x)))
    x, v = solve_integer_dp(p)
    assert p.is_feasible(x) and np.isclose(v, best)


def test_interactions_reduce_objective(tmp_path):
    p = make(tmp_path, interactions=True)
    x = np.ones(p.n, dtype=int)
    lin = p.benefit @ x * p.w_benefit + p.equity @ x * p.w_equity
    assert p.objective(x) < lin


# ---- algoritmul genetic -------------------------------------------------------------------------
def test_repair_is_feasible_and_lamarckian(tmp_path):
    from sada.p2.ga import DynamicGA
    p = make(tmp_path, requires=True)
    p.apply_change({"type": "remove_item", "id": "S5"})
    ga = DynamicGA(p, GA, np.random.default_rng(0))
    ga.pop = np.ones((5, p.n), dtype=int)
    ga.evaluate_population()
    assert all(p.is_feasible(x) for x in ga.pop)           # reparat pe loc, în populație


def test_penalty_ranks_infeasible_below_its_repair(tmp_path):
    from sada.p2.ga import DynamicGA
    p = make(tmp_path)
    ga = DynamicGA(p, {**GA, "constraint": "penalty"}, np.random.default_rng(0))
    x = np.ones(p.n, dtype=int)
    rep = DynamicGA(p, GA, np.random.default_rng(0)).repair(x.copy())
    assert ga.fitness(x.copy()) < p.objective(rep)
    assert not p.is_feasible(x)                              # penalizarea nu repară


def test_ga_reaches_optimum_with_interactions(tmp_path):
    from sada.p2.ga import DynamicGA
    p = make(tmp_path, n=16, interactions=True)
    ga = DynamicGA(p, GA, np.random.default_rng(1))
    h = ga.run(150)
    assert h[-1]["best_objective"] >= 0.99 * solve_milp(p)[1]


def test_integer_branch_runs_and_stays_feasible():
    from sada.p2.ga import DynamicGA
    p = Problem.from_json(ROOT / "data/dev/dev_B_12.json")
    ga = DynamicGA(p, GA, np.random.default_rng(0))
    h = ga.run(80, ChangeSchedule([{"generation": 40, "type": "budget_scale", "factor": 0.8}]))
    assert h[-1]["best_feasible"] and h[-1]["best_objective"] >= 0.97 * solve_integer_dp(p)[1]


# ---- controllerul ----------------------------------------------------------------------------------
@pytest.mark.parametrize("change", [{"type": "budget_scale", "factor": 0.7}, {"type": "remove_item", "id": "S2"},
                                    {"type": "weights", "w_benefit": 0.5, "w_equity": 0.5}])
def test_every_change_type_is_detected_once(tmp_path, change):
    from sada.p2.controller import DynamicGAController
    from sada.p2.ga import DynamicGA
    p = make(tmp_path)
    ga = DynamicGA(p, GA, np.random.default_rng(3))
    ctrl = DynamicGAController({**CTRL, "response": "immigrants"})
    ga.run(80, ChangeSchedule([{"generation": 40, **change}]), ctrl)
    assert ctrl.k.state["detections"] == [40]


def test_sentinel_evaluations_are_counted(tmp_path):
    from sada.p2.controller import DynamicGAController
    from sada.p2.ga import DynamicGA
    p = make(tmp_path)
    ga = DynamicGA(p, GA, np.random.default_rng(0))
    ga.run(10, None, DynamicGAController({**CTRL, "response": "hypermutation"}))
    assert ga.evaluations == 10 * GA["pop_size"] + 10 * CTRL["n_sentinels"]


@pytest.mark.parametrize("resp", ["restart", "full_restart", "archive"])
def test_responses_keep_population_size_and_best(tmp_path, resp):
    from sada.p2.controller import DynamicGAController
    from sada.p2.ga import DynamicGA
    p = make(tmp_path)
    ga = DynamicGA(p, GA, np.random.default_rng(0))
    sched = ChangeSchedule([{"generation": 30, "type": "budget_scale", "factor": 0.6},
                            {"generation": 60, "type": "budget_scale", "factor": 1 / 0.6}])
    ctrl = DynamicGAController({**CTRL, "response": resp})
    h = ga.run(90, sched, ctrl)
    assert ga.pop.shape == (GA["pop_size"], p.n) and h[-1]["best_feasible"]
    if resp == "archive":
        assert len(ctrl.k.state["archive"]) == 2


# ---- frontul Pareto -------------------------------------------------------------------------------------
def test_exact_front_is_nondominated_and_contains_extremes(tmp_path):
    from sada.p2.moo import exact_front
    p = make(tmp_path, n=12, interactions=True)
    F = exact_front(p)
    for a in F:
        assert not any((b >= a).all() and (b > a).any() for b in F)
    qb, qe = p.copy(), p.copy()
    qb.w_benefit, qb.w_equity = 1, 0
    qe.w_benefit, qe.w_equity = 0, 1
    assert np.isclose(F[:, 0].max(), solve_milp(qb)[1]) and np.isclose(F[:, 1].max(), solve_milp(qe)[1])


# ---- experimentul -----------------------------------------------------------------------------------------
needs_data = pytest.mark.skipif(not (ROOT / "data/p2_portofoliu/tm_A_20.json").exists(),
                                reason="lipsește portofoliul (scripts/build_portfolio.py)")


@needs_data
@pytest.mark.parametrize("variant", ["ag_hipermut", "greedy", "aleator"])
def test_run_one_metrics(monkeypatch, variant):
    monkeypatch.chdir(ROOT)
    from sada.config import load_config
    from sada.p2.experiments import run_one
    cfg = load_config("config/default.yaml")
    sc = {**cfg["scenarios"]["tm_A_20"], "_cfg": cfg}
    m = run_one(sc, cfg["variants"][variant], np.random.default_rng(1), 1)
    assert 0 < m["final_ratio"] <= 1 + 1e-9 and 0 <= m["offline_error"] <= 100
    if variant == "ag_hipermut":
        assert m["detection_delay"] == 0 and m["false_alarms"] == 0
