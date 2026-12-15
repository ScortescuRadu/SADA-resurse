"""Teste pentru implementare: costul, algoritmul genetic, optimul exact, controllerele,
acoperirea, perturbările, experimentul. Rulare: pytest -q tests/test_p4_extra.py"""
import itertools
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sada.p4.ga_alloc import UNIT, Problem, exact, genetic, lognormal_excess
from sada.p4.system import TransitSystem

ROOT = Path(__file__).resolve().parents[1]
P = {"cv": 0.25, "w_crowd": 15.0, "window_min": 15}
CTRL = {"window_min": 15, "overload": 0.85, "underuse": 0.30, "max_headway_min": 20,
        "coverage_radius_m": 400, "coverage_headway_min": 20, "max_factor": 3.0, "w_crowd": 15, "load_cv": 0.25}


def test_lognormal_excess_matches_monte_carlo():
    rng = np.random.default_rng(0)
    for m in (60.0, 100.0, 140.0):
        s2 = math.log(1 + 0.25 ** 2)
        L = rng.lognormal(math.log(m) - s2 / 2, math.sqrt(s2), 400_000)
        exc, p = lognormal_excess(np.array([m]), 100.0, 0.25)
        assert abs(exc[0] - np.maximum(L - 100, 0).mean()) < 0.05 * max(1, exc[0])
        assert abs(p[0] - (L > 100).mean()) < 0.01


def small_problem():
    return Problem(D=[300, 60, 150, 220], cap=[100, 100, 100, 180], vh=[1.0, 0.5, 0.8, 1.2],
                   lo=[8, 8, 8, 8], hi=[48, 30, 40, 40], budget=3.2, params=P)


def brute(prob):
    best, bx = math.inf, None
    for x in itertools.product(*(range(l, h + 1) for l, h in zip(prob.lo, prob.hi))):
        x = np.array(x)
        if prob.used(x) <= prob.budget + 1e-9:
            c = prob.cost(x)[0]
            if c < best:
                best, bx = c, x
    return bx, best


def test_exact_equals_brute_force():
    prob = Problem(D=[300, 60, 150], cap=[100, 100, 100], vh=[1.0, 0.5, 0.8], lo=[8, 8, 8], hi=[30, 20, 24],
                   budget=2.4, params=P)
    xb, cb = brute(prob)
    xe, ce = exact(prob)
    assert math.isclose(ce, cb, rel_tol=1e-9) and prob.used(xe) <= prob.budget + 1e-9


def test_ga_reaches_optimum_and_respects_constraints():
    prob = small_problem()
    xe, ce = exact(prob)
    xg, cg, hist = genetic(prob, np.random.default_rng(1), seeds=[np.array([16, 16, 16, 16])])
    assert prob.used(xg) <= prob.budget + 1e-9 and np.all(xg >= prob.lo) and np.all(xg <= prob.hi)
    assert cg <= ce * 1.005                       # cel mult 0,5% peste optim
    assert all(a >= b - 1e-9 for a, b in zip(hist, hist[1:]))   # elitism: nu se înrăutățește


def test_repair_enters_budget_and_fills_it():
    prob = small_problem()
    x = prob.repair(np.array([48, 30, 40, 40]))
    assert prob.used(x) <= prob.budget + 1e-9
    assert prob.budget - prob.used(x) < prob.uvh.min()      # nu mai încape nicio unitate utilă


def two_mode_system():
    routes = ["T1", "T2", "B1", "B2"]
    s = TransitSystem(routes, trips={r: 1.0 for r in routes}, vh_per_trip={"T1": 1.0, "T2": 1.2, "B1": 0.6, "B2": 0.8},
                      capacity={"T1": 180, "T2": 180, "B1": 100, "B2": 100},
                      demand={("T1", 0): 300, ("T2", 0): 40, ("B1", 0): 250, ("B2", 0): 20},
                      mode={"T1": "tramvai", "T2": "tramvai", "B1": "autobuz", "B2": "autobuz"})
    return s


@pytest.mark.parametrize("kind", ["rule", "ga"])
def test_controllers_keep_mode_budgets(kind):
    from sada.p4.controller import GAController, SimpleRuleController
    s = two_mode_system()
    budgets = dict(s.budget_mode)
    ctrl = (SimpleRuleController if kind == "rule" else GAController)(CTRL, rng=np.random.default_rng(0))
    ctrl.step(s, 0)
    for m, b in budgets.items():
        assert s.used_vehicle_hours(m) <= b + 1e-9
    assert s.trips["T1"] > 1.0 and s.trips["B1"] > 1.0
    assert all(s.headway_min(r) <= 20 + 1e-6 for r in s.routes)


def test_rule_uses_vehicles_freed_by_closure():
    from sada.p4.controller import SimpleRuleController
    s = two_mode_system()
    s.close_route("T2", release_vehicles=True)
    ctrl = SimpleRuleController(CTRL)
    ctrl.step(s, 0)
    assert s.trips["T1"] > 1.0 and math.isclose(s.used_vehicle_hours("autobuz"), s.budget_mode["autobuz"])
    assert s.used_vehicle_hours("tramvai") <= s.budget_mode["tramvai"] + 1e-9


def test_close_route_without_release_shrinks_budget():
    s = two_mode_system()
    b = s.budget_mode["tramvai"]
    s.close_route("T2", release_vehicles=False)
    assert math.isclose(s.budget_mode["tramvai"], b - 1.2) and s.trips["T2"] == 0


def test_ga_forecast_profile_and_oracle():
    from sada.p4.controller import GAController
    s = two_mode_system()
    s.demand[("T1", 1)] = 600
    hist = {("T1", 0): 100, ("T1", 1): 200}
    for fc, expect in [("last", 300), ("profile", 600), ("oracle", 600)]:
        c = GAController({**CTRL, "forecast": fc}, history=hist)
        m = c.monitor(s, 0)
        assert math.isclose(c._forecast(s, "T1", m), expect)


# ---- acoperirea și perturbările ---------------------------------------------------------
def test_well_served_stops_and_zone_coverage():
    from sada.p4.coverage import coverage_by_zone, coverage_share, well_served_stops
    sr = pd.DataFrame({"route_id": ["A", "B", "B"], "stop_id": ["1", "2", "3"], "x_m": [0, 1000, 2000],
                       "y_m": [0, 0, 0], "headway_min": [10, 30, 30]})
    ok = well_served_stops(sr, {"B": 15})
    assert set(ok.stop_id) == {"1", "2", "3"}
    assert set(well_served_stops(sr, {}, closed={"A"}).stop_id) == set()
    pop = pd.DataFrame({"x_m": [0, 1000, 5000], "y_m": [0, 0, 0], "population": [10, 30, 60], "zone": ["z", "z", "w"]})
    assert math.isclose(coverage_share(pop, ok), 0.4)
    assert coverage_by_zone(pop, ok) == {"w": 0.0, "z": 1.0}


def test_substitutes_shares():
    from sada.p4.experiments import substitutes
    sr = pd.DataFrame({"route_id": ["X"] * 4 + ["Y"] * 2 + ["Z"],
                       "stop_name": ["a", "b", "c", "d", "a", "b", "c"]})
    sub = substitutes(sr, "X", ["X", "Y", "Z"])
    assert math.isclose(sum(sub.values()), 0.75)          # stația d nu are alternativă
    assert math.isclose(sub["Y"], 0.5) and math.isclose(sub["Z"], 0.25)


# ---- experimentul, pe datele construite ------------------------------------------------------------
needs_data = pytest.mark.skipif(not (ROOT / "data/p4_gtfs/incarcari.csv").exists(),
                                reason="lipsesc datele (scripts/build_dataset.py)")


@needs_data
def test_from_files_budget_matches_s0(monkeypatch):
    monkeypatch.chdir(ROOT)
    from sada.config import load_config
    cfg = load_config("config/default.yaml")
    s = TransitSystem.from_files(cfg)
    s0 = pd.read_csv(cfg["data"]["s0"]).drop_duplicates("route_id").vehicle_hours.sum()
    assert math.isclose(s.used_vehicle_hours() * 8, s0, rel_tol=1e-9)
    assert {"tramvai", "troleibuz", "autobuz"} <= set(s.mode.values()) and 10 <= len(s.routes) <= 15


@needs_data
@pytest.mark.parametrize("variant", ["regula", "alg_genetic"])
def test_simulation_respects_budget_and_is_reproducible(monkeypatch, variant):
    monkeypatch.chdir(ROOT)
    from sada.config import load_config
    from sada.p4.experiments import simulate
    cfg = load_config("config/default.yaml")
    budget = TransitSystem.from_files(cfg).budget_vh * 8
    for scen in ["s0_normal", "inchidere_linie"]:
        a, _ = simulate(cfg, cfg["scenarios"][scen], cfg["variants"][variant], np.random.default_rng(5), 5)
        b, _ = simulate(cfg, cfg["scenarios"][scen], cfg["variants"][variant], np.random.default_rng(5), 5)
        assert a["vehicle_hours"] <= budget + 1e-6
        assert {k: v for k, v in a.items() if k != "decision_ms"} == {k: v for k, v in b.items() if k != "decision_ms"}
    f, _ = simulate(cfg, cfg["scenarios"]["inchidere_linie"], cfg["variants"]["orar_fix"], np.random.default_rng(5), 5)
    assert f["vehicle_hours"] < budget - 1                       # tramvaiele liniei închise stau
