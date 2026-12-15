"""Teste suplimentare pentru coridor, controller și metrici."""
import numpy as np

from sada.config import load_config
from sada.p1.controller import TrafficController, next_regime
from sada.p1.corridor import Corridor
from sada.p1.experiments import recovery_time, simulate

CFG = load_config("config/default.yaml")


def test_vehicles_conserved_and_no_overlap():
    cor = Corridor(CFG, 2000, np.random.default_rng(0))
    for _ in range(900):
        cor.step()
        keys = cor.lane * cor.cells + cor.pos
        assert len(np.unique(keys)) == cor.n, "două vehicule în aceeași celulă"
    entered = len(cor.entry_times)
    assert entered == cor.n + cor.exit_count


def test_incident_cell_stays_empty_and_queue_forms():
    cor = Corridor(CFG, 2000, np.random.default_rng(1))
    cell = int(2000 / CFG["model"]["cell_m"])
    for t in range(1200):
        cor.block(0, cell, 600 <= t < 900)
        cor.step()
        if 600 <= t < 900:
            assert not ((cor.lane == 0) & (cor.pos == cell)).any()
    assert not cor.obstacles


def test_hysteresis_no_flapping():
    c = CFG["controller"]
    r = "liber"
    seq = []
    for d in [29, 31, 28, 26, 24, 31]:     # între exit_dense=25 și enter_dense=30 rămâne aglomerat
        r = next_regime(r, d, c, v=40)
        seq.append(r)
    assert seq == ["liber", "aglomerat", "aglomerat", "aglomerat", "liber", "aglomerat"]
    assert next_regime("liber", 10, c, v=20) == "blocat"     # blocaj detectat după viteză


def test_vsl_reduces_vmax_upstream():
    class Fake:
        n_segments, vmax = 5, 2
        def __init__(self):
            self.segment_rule, self.segment_vmax = ["nasch"] * 5, [2] * 5
        def segment_measurements(self):
            return {"density_veh_km": np.array([10, 10, 10, 90, 10.]), "speed_km_h": np.array([45, 45, 45, 5, 45.])}
        def set_rule(self, s, r): self.segment_rule[s] = r
        def set_vmax(self, s, v): self.segment_vmax[s] = v
    cor = Fake()
    ctrl = TrafficController({**CFG["controller"], "vsl_upstream": 2})
    ctrl.step(cor, 30)
    assert cor.segment_rule[3] == "sts" and cor.segment_vmax[1:3] == [1, 1] and cor.segment_vmax[0] == 2


def test_recovery_time():
    t = np.arange(0, 1000)
    v = np.full(1000, 40.0)
    v[500:620] = 10.0
    assert recovery_time(t, v, 500, 600, 30) >= 20


def test_run_is_reproducible():
    scen = {**CFG["scenarios"]["incident"], "_cfg": {**CFG, "model": {**CFG["model"], "duration_s": 2100}}}
    a = simulate(scen, CFG["variants"]["adaptiv"], np.random.default_rng(5))
    b = simulate(scen, CFG["variants"]["adaptiv"], np.random.default_rng(5))
    assert a == b or all((x != x and y != y) or x == y for x, y in zip(a.values(), b.values()))
