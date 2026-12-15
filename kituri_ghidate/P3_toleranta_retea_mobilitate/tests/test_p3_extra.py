"""Teste pentru implementare: rezervele, defectele, cele trei niveluri, experimentul, buclele.
Rulare: pytest -q tests/test_p3_extra.py"""
import json
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
import pytest

from sada.p3 import failures, routes
from sada.p3.graph_io import path_edges
from sada.p3.recovery import HierarchicalRecovery, NetworkState


def grid_graph(n=6):
    G = nx.MultiDiGraph(nx.grid_2d_graph(n, n).to_directed())
    G = nx.relabel_nodes(G, {v: f"{v[0]}_{v[1]}" for v in G.nodes})
    for u, v, k in G.edges(keys=True):
        G[u][v][k]["length"] = 100.0
    for v in G.nodes:
        G.nodes[v].update(x=float(v.split("_")[1]), y=float(v.split("_")[0]), population=10.0)
    return G


@pytest.fixture
def G():
    return grid_graph()


@pytest.fixture
def pairs():
    return pd.DataFrame({"origin": ["0_0", "0_5", "2_2", "5_0"], "destination": ["5_5", "5_0", "4_3", "0_4"],
                         "priority": [True, False, False, False]})


# ---- rutele ------------------------------------------------------------------------
def test_street_disjoint_backup_avoids_opposite_direction(G):
    p = routes.primary_route(G, "0_0", "3_3")
    b = routes.backup_route(G, "0_0", "3_3", p, mode="street")
    streets = {frozenset(e) for e in zip(p[:-1], p[1:])}
    assert b and not any(frozenset(e) in streets for e in zip(b[:-1], b[1:]))


def trap():
    """Topologia capcană (Bhandari): drumul minim s-1-2-t blochează orice rezervă disjunctă,
    deși perechea s-1-t / s-2-t există."""
    G = nx.MultiDiGraph()
    for u, v, w in [("s", "1", 1), ("1", "2", 1), ("2", "t", 1), ("s", "2", 3), ("1", "t", 3)]:
        G.add_edge(u, v, length=float(w))
    return G


def test_trap_topology_naive_fails_suurballe_finds_pair():
    G = trap()
    p = routes.primary_route(G, "s", "t")
    assert p == ["s", "1", "2", "t"]
    assert routes.backup_route(G, "s", "t", p, mode="edge") is None
    pair = routes.disjoint_pair(G, "s", "t")
    assert pair is not None
    e1, e2 = (set(zip(q[:-1], q[1:])) for q in pair)
    assert not e1 & e2 and all(q[0] == "s" and q[-1] == "t" for q in pair)
    assert sorted(routes.route_cost(G, q) for q in pair) == [4.0, 4.0]


def test_least_shared_route_shares_only_the_bottleneck():
    G = grid_graph(4)
    G.add_edge("x", "0_0", length=50.0)          # nodul x are o singură ieșire
    G.add_edge("0_0", "x", length=50.0)
    p = routes.primary_route(G, "x", "3_3")
    assert routes.backup_route(G, "x", "3_3", p) is None
    q = routes.least_shared_route(G, "x", "3_3", [p])
    assert q is not None and routes.shared_edges(q, [p]) == 1


def test_precompute_with_backups_and_partial(G, pairs):
    R = routes.precompute(G, pairs, n_backups=2, partial=True)
    for od, r in R.items():
        assert len(r["alternatives"]) == 2 and r["backup_shared"] == 0
        a, b = r["alternatives"]
        assert not {frozenset(e) for e in zip(a[:-1], a[1:])} & {frozenset(e) for e in zip(b[:-1], b[1:])}


# ---- defectele -----------------------------------------------------------------------
def test_targeted_adaptive_returns_distinct_edges(G):
    imp = failures.edge_importance(G, k=None)
    e = failures.targeted_failures(G, 0.1, imp, recompute=True, k=None, every=3)
    assert len(e) == round(0.1 * G.number_of_edges()) and len(set(e)) == len(e)
    assert e[0] == max(imp, key=imp.get)


def test_group_phases_formats(G):
    scen = {"faze": [[["0_0", "0_1", 0]], [["1_1", "1_2"]]]}
    ph = failures.group_phases(G, scen)
    assert ph == [[("0_0", "0_1", 0)], [("1_1", "1_2", 0)]]
    assert failures.group_failure(G, {"muchii": [["0_0", "0_1", 0], ["9_9", "0_0", 0]]}) == [("0_0", "0_1", 0)]


# ---- cele trei niveluri -----------------------------------------------------------------
def mid(G, r):
    """Muchia din mijlocul unei rute (nu taie nodurile de capăt)."""
    e = path_edges(G, r)
    return [e[len(e) // 2]]


def cut_around(G, node):
    return [(u, v, k) for u, v, k in G.edges(keys=True) if node in (u, v)]


def test_level3_serves_priority_when_backup_is_also_down(G, pairs):
    R = routes.precompute(G, pairs)
    st = NetworkState(G, pairs, R)
    od = ("0_0", "5_5")
    st.fail(mid(G, R[od]["primary"]) + mid(G, R[od]["backup"]))
    ctrl = HierarchicalRecovery({"recovery": {"level3_budget": 0}})
    ctrl.step(st, 1)
    assert st.level[od] == 3 and st.route_ok(st.current[od])     # prioritară: în afara bugetului


def test_budget_defers_non_priority_pairs(G, pairs):
    R = routes.precompute(G, pairs)
    st = NetworkState(G, pairs, R)
    for od in R:
        st.fail(mid(G, R[od]["primary"]) + mid(G, R[od]["backup"]))
    ctrl = HierarchicalRecovery({"recovery": {"level3_budget": 1}})
    ctrl.step(st, 1)
    assert len(ctrl.k.state["pending"]) >= 1
    for t in range(2, 6):
        ctrl.step(st, t)
    reach = sum(nx.has_path(st.view(), *od) for od in R) / len(R)
    assert not ctrl.k.state["pending"] and st.served_share() == reach


def test_unreachable_pair_is_marked_degraded(G, pairs):
    R = routes.precompute(G, pairs)
    st = NetworkState(G, pairs, R)
    st.fail(cut_around(G, "4_3"))                              # destinația izolată
    ctrl = HierarchicalRecovery({})
    ctrl.step(st, 1)
    assert st.level[("2_2", "4_3")] == -1 and st.current[("2_2", "4_3")] is None


def test_capacity_limits_diverted_pairs():
    G = grid_graph(5)
    pairs = pd.DataFrame({"origin": ["0_0"] * 4, "destination": ["4_4", "4_3", "3_4", "4_2"], "priority": [False] * 4})
    R = routes.precompute(G, pairs)
    for cap, expect_all in [(1, False), (None, True)]:
        st = NetworkState(G, pairs, R)
        st.fail([e for od in R for e in path_edges(G, R[od]["primary"]) + path_edges(G, R[od]["backup"])][:30])
        ctrl = HierarchicalRecovery({"recovery": {"edge_capacity": cap, "level3_budget": 100}})
        for t in range(1, 3):
            ctrl.step(st, t)
        load = ctrl.k.state["load"]
        if cap:
            assert max(load.values(), default=0) <= cap
        reach = all(nx.has_path(st.view(), *od) for od in R)
        if expect_all and reach:
            assert st.served_share() == 1.0


def test_index_and_full_scan_reach_same_state(G, pairs):
    R = routes.precompute(G, pairs)
    fail = failures.random_failures(G, 0.08, np.random.default_rng(3))
    out = {}
    for lv in ["level2", "all"]:
        st = NetworkState(G, pairs, R)
        st.fail(fail)
        ctrl = HierarchicalRecovery({"recovery": {"level3_budget": 0, "level3_scope": "priority"}}, levels=lv)
        ctrl.step(st, 1)
        out[lv] = ({od for od in R if st.level[od] == 2}, ctrl.k.state["detect_checks"])
    assert out["level2"][0] == out["all"][0]                    # aceleași comutări pe rezervă
    assert out["all"][1] <= out["level2"][1]                     # indexul verifică mai puține rute


def test_oracle_serves_every_reachable_pair(G, pairs):
    R = routes.precompute(G, pairs)
    st = NetworkState(G, pairs, R)
    st.fail(failures.random_failures(G, 0.2, np.random.default_rng(1)))
    HierarchicalRecovery({}, levels="oracle").step(st, 1)
    for od in R:
        assert st.route_ok(st.current[od]) == nx.has_path(st.view(), *od)


def test_log_has_no_internal_lists(G, pairs, tmp_path):
    R = routes.precompute(G, pairs)
    st = NetworkState(G, pairs, R)
    st.fail(path_edges(G, R[("0_0", "5_5")]["primary"])[:1])
    ctrl = HierarchicalRecovery({}, log_path=tmp_path / "log.jsonl")
    ctrl.step(st, 1)
    entry = json.loads((tmp_path / "log.jsonl").read_text().splitlines()[0])
    assert entry["action"]["nivel2"] == 1 and "_ops" not in entry["action"] and "_work" not in entry["assessment"]


# ---- experimentul, pe un set de date mic -----------------------------------------------------
@pytest.fixture
def mini_cfg(tmp_path, G, pairs):
    nx.write_graphml(G, tmp_path / "g.graphml")
    pairs.to_csv(tmp_path / "od.csv", index=False)
    (tmp_path / "s.json").write_text(json.dumps({"rand": {"faze": [[["1_1", "1_2", 0], ["1_2", "1_1", 0]],
                                                                     [["2_2", "2_3", 0]]]}}))
    return {"data": {"graph": str(tmp_path / "g.graphml"), "od_pairs": str(tmp_path / "od.csv"),
                     "group_scenarios": str(tmp_path / "s.json")},
            "od": {"weight": "length"}, "failures": {"max_frac": 0.1, "steps": 4, "importance_k": None},
            "recovery": {"horizon": 3}}


def test_simulate_metrics_and_determinism(mini_cfg):
    from sada.p3.experiments import simulate
    sc = {"failure": "random"}
    a, _ = simulate(mini_cfg, sc, {"levels": "all"}, np.random.default_rng(7), 7)
    b, _ = simulate(mini_cfg, sc, {"levels": "all"}, np.random.default_rng(7), 7)
    n, _ = simulate(mini_cfg, sc, {"levels": "none"}, np.random.default_rng(7), 7)
    assert a == {**b, "ctrl_time_ms": a["ctrl_time_ms"]}
    assert a["od_connected_pct"] >= n["od_connected_pct"] and np.isnan(n["recovery_steps"])
    assert a["od_connected_pct"] <= a["reachable_pct"] + 1e-9
    assert all(f"conn_s{i}" in a for i in range(1, 5))
    g, tr = simulate(mini_cfg, {"failure": "group", "group": "rand"}, {"levels": "all"}, np.random.default_rng(0), 0,
                     record=True)
    assert len(tr["trace"]) == 2 + 3 and g["failed_edges"] == 3


# ---- buclele ----------------------------------------------------------------------------------
CA_DIR = Path(__file__).resolve().parents[1] / "data" / "ca"
needs_ca = pytest.mark.skipif(not (CA_DIR / "Byl-Loop.rule").exists(), reason="lipsesc regulile din Golly (data/ca)")


@needs_ca
@pytest.mark.parametrize("name", ["Byl-Loop", "Langtons-Loops"])
def test_rule_table_equals_golly_tree(name):
    from sada.p3.loops import verify_against_tree
    assert verify_against_tree(CA_DIR / f"{name}.rule")["identical"]


@needs_ca
def test_byl_loop_replicates_every_25_steps():
    from sada.p3.loops import replication_events, run_colony
    r = run_colony(CA_DIR / "Byl-Loop.rule", CA_DIR / "Byl-Loop.rle", 80, 52, min_cells=6)
    ev = replication_events(r["series"])
    assert ev[0] == 25 and ev.count(50) >= 1


def test_find_copies_all_rotations():
    from sada.p3.loops import find_copies
    p = np.array([[1, 2, 0], [0, 3, 1]], dtype=np.int16)
    g = np.zeros((12, 12), dtype=np.int16)
    g[1:3, 1:4] = p
    g[6:9, 6:8] = np.rot90(p)
    found = find_copies(g, p)
    assert (1, 1, 0) in found and (6, 6, 1) in found and len(found) == 2


def test_priority_pairs_ignore_capacity():
    G = grid_graph(5)
    pairs = pd.DataFrame({"origin": ["0_0"] * 3, "destination": ["4_4", "4_3", "3_4"], "priority": [True] * 3})
    R = routes.precompute(G, pairs)
    st = NetworkState(G, pairs, R)
    st.fail([e for od in R for e in mid(G, R[od]["primary"]) + mid(G, R[od]["backup"])])
    HierarchicalRecovery({"recovery": {"edge_capacity": 1}}).step(st, 1)
    for od in R:
        assert st.route_ok(st.current[od]) == nx.has_path(st.view(), *od)
