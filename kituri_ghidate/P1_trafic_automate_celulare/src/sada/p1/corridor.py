"""Coridorul urban: 2-3 benzi, intrare și ieșire deschise, tronsoane de măsurare.

Reprezentare: un vector pe vehicul (bandă, celulă, viteză, momentul intrării,
blocat la pasul anterior). La fiecare pas (GHID.md, pasul 5):

  0. sosiri la intrare: rng.poisson(inflow_per_step) vehicule, puse în coada
     benzii cu cea mai scurtă coadă;
  1. schimbarea benzii, în paralel: un vehicul trece pe banda vecină dacă în față
     pe banda lui are gap < min(v + 1, vmax), pe banda vecină are un gap mai mare,
     celula vecină e liberă și în spate are cel puțin vmax celule libere;
  2. NaSch în paralel, cu regula (și vmax) tronsonului în care se află vehiculul
     (regulile sunt în nasch.nasch_velocities, EXERCIȚIUL 1);
  3. ieșirea: vehiculele care depășesc ultima celulă dispar, cu timpul de parcurs;
  4. intrarea: din fiecare coadă intră un vehicul dacă prima celulă e liberă.

Incidentul e o celulă blocată pe o bandă: un obstacol cu viteza 0 care nu se mișcă.
"""
from __future__ import annotations

from collections import deque

import numpy as np

from .nasch import RULES, nasch_velocities

BIG = 10**6


class Corridor:
    def __init__(self, cfg: dict, inflow_veh_h: float, rng: np.random.Generator):
        m = cfg["model"]
        self.rng = rng
        self.lanes = int(m["lanes"])
        self.cell_m = float(m["cell_m"])
        self.cells = int(round(m["length_m"] / m["cell_m"]))
        self.segment_cells = int(round(m["segment_m"] / m["cell_m"]))
        # ultimul tronson preia restul de celule (nu lăsăm un tronson de 3 celule)
        self.n_segments = max(1, int(round(self.cells / self.segment_cells)))
        self.seg_of_cell = np.minimum(np.arange(self.cells) // self.segment_cells, self.n_segments - 1)
        self.seg_len_cells = np.bincount(self.seg_of_cell, minlength=self.n_segments)
        self.vmax, self.p, self.p0 = int(m["vmax"]), float(m["p"]), float(m["p0"])
        self.p_lane_change = float(m.get("p_lane_change", 1.0))
        self.dt = m["dt_s"]
        self.set_inflow(inflow_veh_h)
        # regula și viteza maximă pe fiecare tronson; controllerul le schimbă
        self.segment_rule = ["nasch"] * self.n_segments
        self.segment_vmax = [self.vmax] * self.n_segments
        self.t = 0
        self.travel_times: list[float] = []   # completat la ieșirea vehiculelor
        self.exit_times: list[float] = []
        self.wait_times: list[float] = []     # așteptarea la intrare (coada)
        self.entry_times: list[float] = []
        self.exit_count = 0
        # vehiculele din coridor
        self.lane = np.empty(0, dtype=int)
        self.pos = np.empty(0, dtype=int)
        self.vel = np.empty(0, dtype=int)
        self.t_in = np.empty(0, dtype=float)
        self.blocked = np.empty(0, dtype=bool)
        self.obstacles: set[tuple[int, int]] = set()
        self.queues = [deque() for _ in range(self.lanes)]   # momentele sosirii
        # istoricul pe pași, pentru măsurători mediate pe fereastră
        window_s = float(cfg.get("controller", {}).get("window_s", 60))
        self._hist = deque(maxlen=max(1, int(round(window_s / self.dt))))

    # ------------------------------------------------------------ comenzi
    def set_inflow(self, inflow_veh_h: float) -> None:
        self.inflow_veh_h = float(inflow_veh_h)
        self.inflow_per_step = self.inflow_veh_h / 3600.0 * self.dt

    def set_rule(self, segment: int, rule: str) -> None:
        if rule not in RULES:
            raise ValueError(f"regula trebuie să fie una dintre {RULES}")
        self.segment_rule[segment] = rule

    def set_vmax(self, segment: int, vmax: int) -> None:
        self.segment_vmax[segment] = int(max(1, min(vmax, self.vmax)))

    def block(self, lane: int, cell: int, active: bool) -> None:
        """Incidentul: o celulă blocată (un vehicul oprit) pe o bandă."""
        key = (int(lane), int(cell))
        if active and key not in self.obstacles:
            # vehiculul aflat chiar în celula aceea e scos (devine el obstacolul)
            here = (self.lane == lane) & (self.pos == cell)
            if here.any():
                self._remove(~here)
            self.obstacles.add(key)
        elif not active:
            self.obstacles.discard(key)

    # ------------------------------------------------------------ ajutoare
    @property
    def n(self) -> int:
        return len(self.pos)

    @property
    def queue_length(self) -> int:
        return sum(len(q) for q in self.queues)

    def _remove(self, keep: np.ndarray) -> None:
        self.lane, self.pos, self.vel = self.lane[keep], self.pos[keep], self.vel[keep]
        self.t_in, self.blocked = self.t_in[keep], self.blocked[keep]

    def _occupied(self):
        """Pentru fiecare bandă: indicii celulelor ocupate (vehicule + obstacole), sortați."""
        occ = []
        for ln in range(self.lanes):
            cells = self.pos[self.lane == ln]
            obs = [c for (l, c) in self.obstacles if l == ln]
            occ.append(np.sort(np.concatenate([cells, np.array(obs, dtype=int)])))
        return occ

    @staticmethod
    def _gap_ahead(occ: np.ndarray, x: np.ndarray) -> np.ndarray:
        j = np.searchsorted(occ, x, side="right")
        nxt = np.append(occ, BIG)[j]
        return np.where(nxt >= BIG, BIG, nxt - x - 1)

    @staticmethod
    def _gap_behind(occ: np.ndarray, x: np.ndarray) -> np.ndarray:
        j = np.searchsorted(occ, x, side="left") - 1
        prv = np.where(j >= 0, occ[np.maximum(j, 0)] if len(occ) else 0, -1)
        return np.where(j >= 0, x - prv - 1, x)        # fără vehicul în spate: distanța până la intrare

    @staticmethod
    def _is_free(occ: np.ndarray, x: np.ndarray) -> np.ndarray:
        j = np.searchsorted(occ, x)
        return np.append(occ, -1)[j] != x

    def _gaps(self, occ) -> np.ndarray:
        g = np.empty(self.n, dtype=np.int64)
        for ln in range(self.lanes):
            sel = self.lane == ln
            g[sel] = self._gap_ahead(occ[ln], self.pos[sel])
        return g

    # ------------------------------------------------------------ dinamica
    def _change_lanes(self) -> None:
        if self.n == 0 or self.lanes < 2:
            return
        occ = self._occupied()
        g_own = self._gaps(occ)
        vmax_here = np.asarray(self.segment_vmax)[self.seg_of_cell[self.pos]]
        want = g_own < np.minimum(self.vel + 1, vmax_here)
        if self.p_lane_change < 1.0:
            want &= self.rng.random(self.n) < self.p_lane_change
        best_gap = np.full(self.n, -1, dtype=np.int64)
        target = self.lane.copy()
        for d in (-1, +1):
            tl = self.lane + d
            ok = want & (tl >= 0) & (tl < self.lanes)
            g_t = np.full(self.n, -1, dtype=np.int64)
            for ln in range(self.lanes):
                sel = ok & (tl == ln)
                if not sel.any():
                    continue
                x = self.pos[sel]
                free = self._is_free(occ[ln], x)
                ga = self._gap_ahead(occ[ln], x)
                gb = self._gap_behind(occ[ln], x)
                g_t[sel] = np.where(free & (gb >= self.vmax), ga, -1)
            better = (g_t > g_own) & (g_t > best_gap)
            target = np.where(better, tl, target)
            best_gap = np.where(better, g_t, best_gap)
        movers = np.flatnonzero(target != self.lane)
        if len(movers) == 0:
            return
        # conflicte (două vehicule spre aceeași celulă, din benzi opuse): câștigă cel din banda mai mică
        key = target[movers] * self.cells + self.pos[movers]
        order = np.lexsort((self.lane[movers], key))
        _, first = np.unique(key[order], return_index=True)
        winners = movers[order[first]]
        self.lane[winners] = target[winners]

    def step(self) -> None:
        now = self.t * self.dt
        # 0. sosiri: fiecare vehicul nou merge la coada cea mai scurtă
        for _ in range(self.rng.poisson(self.inflow_per_step)):
            lens = np.array([len(q) for q in self.queues])
            ln = self.rng.choice(np.flatnonzero(lens == lens.min()))
            self.queues[ln].append(now)

        # 1. schimbarea benzii
        self._change_lanes()

        # 2. NaSch, în paralel, cu regula fiecărui tronson
        if self.n:
            occ = self._occupied()
            gaps = self._gaps(occ)
            seg = self.seg_of_cell[self.pos]
            rule = np.asarray(self.segment_rule)[seg]
            vmax = np.asarray(self.segment_vmax)[seg]
            # regulile de mișcare: funcția din EXERCIȚIUL 1 (nasch.py)
            v, self.blocked = nasch_velocities(self.vel, gaps, vmax, self.p, self.p0,
                                               rule, self.blocked, self.rng)
            v = np.asarray(v, dtype=int)
            self.vel = v
            self.pos = self.pos + v

            # 3. ieșirea
            out = self.pos >= self.cells
            if out.any():
                t_exit = (self.t + 1) * self.dt
                tt = t_exit - self.t_in[out]
                self.travel_times.extend(tt.tolist())
                self.exit_times.extend([t_exit] * int(out.sum()))
                self.exit_count += int(out.sum())
                self._remove(~out)

        # 4. intrarea: câte un vehicul pe bandă, dacă prima celulă e liberă
        occ = self._occupied()
        t_in = (self.t + 1) * self.dt
        new_l, new_v = [], []
        for ln in range(self.lanes):
            if self.queues[ln] and self._is_free(occ[ln], np.array([0]))[0]:
                arrival = self.queues[ln].popleft()
                self.wait_times.append(t_in - arrival)
                self.entry_times.append(t_in)
                g = int(self._gap_ahead(occ[ln], np.array([0]))[0])
                new_l.append(ln)
                new_v.append(min(self.segment_vmax[0], g))
        if new_l:
            k = len(new_l)
            self.lane = np.concatenate([self.lane, new_l])
            self.pos = np.concatenate([self.pos, np.zeros(k, dtype=int)])
            self.vel = np.concatenate([self.vel, new_v])
            self.t_in = np.concatenate([self.t_in, np.full(k, t_in)])
            self.blocked = np.concatenate([self.blocked, np.zeros(k, dtype=bool)])

        # măsurători pe tronsoane, pentru fereastra controllerului
        seg = self.seg_of_cell[self.pos]
        cnt = np.bincount(seg, minlength=self.n_segments)
        vsum = np.bincount(seg, weights=self.vel, minlength=self.n_segments)
        self._hist.append((cnt, vsum))
        self.t += 1

    # ------------------------------------------------------------ măsurători
    def segment_measurements(self) -> dict:
        """Medii pe ultima fereastră (controller.window_s), pe fiecare tronson:
        {"density_veh_km": [veh/km/bandă], "speed_km_h": [km/h], "queue": vehicule la intrare}."""
        if not self._hist:
            z = np.zeros(self.n_segments)
            free = np.asarray(self.segment_vmax) * self.cell_m / self.dt * 3.6
            return {"density_veh_km": z, "speed_km_h": free.astype(float), "queue": self.queue_length}
        cnt = np.sum([h[0] for h in self._hist], axis=0).astype(float)
        vsum = np.sum([h[1] for h in self._hist], axis=0)
        steps = len(self._hist)
        seg_km = self.seg_len_cells * self.cell_m / 1000.0
        density = cnt / steps / (seg_km * self.lanes)
        free_v = np.asarray(self.segment_vmax, dtype=float)
        v_cells = np.where(cnt > 0, vsum / np.maximum(cnt, 1), free_v)
        speed = v_cells * self.cell_m / self.dt * 3.6
        return {"density_veh_km": density, "speed_km_h": speed, "queue": self.queue_length}

    def instant_segment_speed(self) -> np.ndarray:
        """Viteza medie [km/h] pe tronsoane la pasul curent (fără mediere)."""
        seg = self.seg_of_cell[self.pos]
        cnt = np.bincount(seg, minlength=self.n_segments)
        vsum = np.bincount(seg, weights=self.vel, minlength=self.n_segments)
        v = np.where(cnt > 0, vsum / np.maximum(cnt, 1), np.asarray(self.segment_vmax, float))
        return v * self.cell_m / self.dt * 3.6, cnt

    def occupancy(self) -> np.ndarray:
        """Matrice benzi × celule: -1 gol, -2 obstacol, altfel viteza (pentru diagrame)."""
        grid = np.full((self.lanes, self.cells), -1, dtype=int)
        grid[self.lane, self.pos] = self.vel
        for ln, c in self.obstacles:
            grid[ln, c] = -2
        return grid
