"""Starea sistemului de transport pe care o gestionează controllerul.

Totul se socotește pe ferestre de 15 minute:
  trips[r]        curse ale liniei r în fereastra curentă (pot fi fracționare în model)
  vh_per_trip[r]  ore-vehicul consumate de o cursă (durata + întoarcerea la capăt)
  capacity[r]     locuri într-un vehicul al liniei r
  demand[(r, w)]  pasageri ai liniei r în fereastra w (din tabelul de încărcări)
  mode[r]         tramvai / troleibuz / autobuz: vehiculele nu se mută între moduri

Bugetul de flotă este numărul de ore-vehicul pe fereastră din orarul S0 și
rămâne constant. În plus, bugetul se socotește separat pe mod (un tramvai nu
poate circula pe o linie de autobuz): budget_mode[m].

Convenții (implementarea): trips[r] = curse PE SENS în fereastra de 15 minute, deci
intervalul e 15 / trips[r]; vh_per_trip[r] = orele-vehicul ale unei perechi de curse
(câte una pe fiecare sens, plus întoarcerile la capăt); passengers(r, w) = pasagerii din
secțiunea cea mai încărcată a liniei, în sensul cel mai încărcat.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class TransitSystem:
    routes: list
    trips: dict
    vh_per_trip: dict
    capacity: dict
    demand: dict
    window_min: int = 15
    budget_vh: float | None = None
    window: int = 0
    closed: set = field(default_factory=set)
    demand_factor: dict = field(default_factory=dict)     # perturbări: linie -> factor
    mode: dict = field(default_factory=dict)              # linie -> mod (implicit: același mod)
    budget_mode: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.budget_vh is None:
            self.budget_vh = self.used_vehicle_hours()
        for r in self.routes:
            self.mode.setdefault(r, "toate")
        if not self.budget_mode:
            for m in set(self.mode.values()):
                self.budget_mode[m] = self.used_vehicle_hours(m)

    # ------------------------------------------------------------ măsurători
    def used_vehicle_hours(self, mode: str | None = None) -> float:
        return float(sum(self.trips[r] * self.vh_per_trip[r] for r in self.routes
                         if mode is None or self.mode[r] == mode))

    def headway_min(self, r) -> float:
        return self.window_min / self.trips[r] if self.trips[r] > 0 else math.inf

    def passengers(self, r, w: int | None = None) -> float:
        w = self.window if w is None else w
        return float(self.demand.get((r, w), 0.0)) * self.demand_factor.get(r, 1.0)

    def load_factor(self, r, w: int | None = None) -> float:
        offered = self.trips[r] * self.capacity[r]
        pax = self.passengers(r, w)
        return pax / offered if offered > 0 else (math.inf if pax > 0 else 0.0)

    def mean_wait_min(self, w: int | None = None) -> float:
        """Timpul mediu de așteptare (jumătate din interval), ponderat cu pasagerii."""
        tot = sum(self.passengers(r, w) for r in self.routes if r not in self.closed)
        if tot == 0:
            return 0.0
        return sum(self.passengers(r, w) * self.headway_min(r) / 2 for r in self.routes
                   if r not in self.closed and self.trips[r] > 0) / tot

    # ------------------------------------------------------------ acțiuni
    def move_trip(self, src, dst, n: float = 1.0) -> None:
        """Mută n curse de pe src pe dst, convertind prin ore-vehicul (bugetul rămâne același)."""
        vh = n * self.vh_per_trip[src]
        self.trips[src] -= n
        self.trips[dst] += vh / self.vh_per_trip[dst]

    def close_route(self, r, release_vehicles: bool) -> None:
        """Scoate linia din circulație. Dacă release_vehicles, bugetul rămâne același (vehiculele
        pot fi folosite pe alte linii); altfel bugetul scade cu orele-vehicul ale liniei."""
        if not release_vehicles:
            self.budget_vh -= self.trips[r] * self.vh_per_trip[r]
            self.budget_mode[self.mode[r]] -= self.trips[r] * self.vh_per_trip[r]
        self.trips[r] = 0.0
        self.closed.add(r)

    def advance(self) -> None:
        self.window += 1

    # ------------------------------------------------------------ construire
    @classmethod
    def from_files(cls, cfg: dict) -> "TransitSystem":
        """Sistemul din data/s0.csv (curse și ore-vehicul pe linie, în fereastra de vârf),
        tabelul de încărcări și capacitățile pe mod (GHID.md, pasul 3)."""
        import pandas as pd
        s0 = pd.read_csv(cfg["data"]["s0"])
        g = s0.groupby("route_id", sort=False).agg(n_dir=("n_trips", "mean"), vh=("vehicle_hours", "first"),
                                                   mode=("mode", "first"))
        win = cfg["controller"]["window_min"]
        n_win = _window_minutes(cfg["gtfs"]["window"]) / win
        cap = pd.read_csv(cfg["data"]["capacities"]).set_index("mode")["capacity"]
        loads = pd.read_csv(cfg["data"]["loads"])
        routes = list(g.index)
        demand = {(r.route_id, int(r.window)): float(r.passengers) for r in loads.itertuples() if r.route_id in g.index}
        return cls(routes=routes,
                   trips={r: float(g.n_dir[r] / n_win) for r in routes},
                   vh_per_trip={r: float(g.vh[r] / g.n_dir[r]) for r in routes},
                   capacity={r: float(cap[g["mode"][r]]) for r in routes},
                   demand=demand, window_min=win, mode={r: g["mode"][r] for r in routes})


def _window_minutes(window) -> float:
    def m(t):
        h, mi, s = (int(x) for x in t.split(":"))
        return 60 * h + mi + s / 60
    return m(window[1]) - m(window[0])
