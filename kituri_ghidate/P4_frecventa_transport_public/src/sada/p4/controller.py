"""Controllerele pentru frecvență (GHID.md, pașii 4–5).

EXERCIȚIUL 1 e în acest fișier: metoda `plan` a lui SimpleRuleController (regula simplă).
Ghidul complet e în EXERCITII/01_regula_simpla.md. Controllerul cu algoritm genetic (GAController)
e gata și folosește funcțiile din EXERCIȚIUL 2 (ga_alloc.py).

Ambele lucrează pe ferestre de 15 minute simulate, primesc un `sada.p4.system.TransitSystem`
și păstrează totalul de ore-vehicul al fiecărui mod (un tramvai nu poate circula pe o linie de
autobuz). La sfârșitul ferestrei w, controllerul vede încărcările din w și alege cursele din w+1.
Diferă doar în etapa P.

| Etapă | Concret |
|---|---|
| M | pasagerii și gradul de încărcare al fiecărei linii în fereastra care s-a încheiat |
| A | liniile peste `overload` (85%) și sub `underuse` (30%); bugetul nefolosit pe mod |
| P | regula: o cursă pe oră și pe sens de la linia cea mai goală la cea mai plină, pe mod; GA: alocarea întreagă pe fiecare mod (ga_alloc.py) |
| E | cursele pe linie pentru fereastra următoare |
| K | orarul S0, limitele pe linie, profilul istoric al cererii (pentru prognoză), jurnalul |
"""
from __future__ import annotations

import math
import time

import numpy as np

from sada.mapek import Controller

from . import ga_alloc
from .ga_alloc import UNIT


class SimpleRuleController(Controller):
    """P: pentru fiecare linie supraaglomerată (de la cea mai plină), mută o cursă pe oră și
    pe sens (orele-vehicul echivalente) de pe linia cea mai puțin încărcată a aceluiași mod,
    dacă aceasta nu e supraaglomerată și rămâne cu intervalul ≤ max_headway_min (sau cel din S0,
    dacă S0 era deja peste). Orele-vehicul rămase libere pe un mod (de exemplu, de la o linie
    închisă) merg tot la linia cea mai plină."""

    def __init__(self, config: dict | None = None, log_path=None, log_every_step: bool = False, rng=None):
        super().__init__(config, log_path, log_every_step)
        c = self.k.config
        self.overload, self.underuse = c.get("overload", 0.85), c.get("underuse", 0.30)
        self.max_hw = c.get("max_headway_min", 20)
        self.step_trips = c.get("rule_step_per_hour", 1.0) / 60 * c.get("window_min", 15)
        self.max_factor = c.get("max_factor", 3.0)
        self.rng = rng if rng is not None else np.random.default_rng(0)
        self._sys = None

    # ---- K ----------------------------------------------------------------------------
    def _init_knowledge(self, s):
        st = self.k.state
        st["s0"] = dict(s.trips)
        min_trips = s.window_min / self.max_hw
        st["lo"] = {r: min(s.trips[r], min_trips) for r in s.routes}
        st["hi"] = {r: self.max_factor * s.trips[r] for r in s.routes}

    # ---- M ----------------------------------------------------------------------------
    def monitor(self, system, t):
        self._sys = system
        if "s0" not in self.k.state:
            self._init_knowledge(system)
        open_ = [r for r in system.routes if r not in system.closed]
        return {"window": system.window,
                "pax": {r: round(system.passengers(r), 1) for r in open_},
                "load": {r: round(system.load_factor(r), 3) for r in open_},
                "trips": {r: round(system.trips[r], 3) for r in open_}}

    # ---- A ----------------------------------------------------------------------------
    def analyze(self, m, t):
        s = self._sys
        slack = {mo: s.budget_mode[mo] - s.used_vehicle_hours(mo) for mo in s.budget_mode}
        return {"supraaglomerate": sorted((r for r, v in m["load"].items() if v > self.overload),
                                          key=lambda r: -m["load"][r]),
                "subutilizate": sorted(r for r, v in m["load"].items() if v < self.underuse),
                "buget_liber": {k: round(v, 3) for k, v in slack.items() if v > 1e-6},
                "_m": m}

    # ===================================================================================
    #  EXERCIȚIUL 1: PLAN, regula simplă
    #  Ghidul complet: EXERCITII/01_regula_simpla.md
    # ===================================================================================
    def plan(self, a, t):
        """Mută curse de pe liniile goale pe cele pline, pentru fereastra următoare.

        Primiți a (de la analyze, gata):
          a["supraaglomerate"]   liniile peste 85% încărcare, de la cea mai plină în jos
          a["_m"]["load"]        {linie: gradul de încărcare} în fereastra care s-a încheiat
          a["_m"]["trips"]       {linie: curse PE SENS în fereastra de 15 minute}
        Și aveți (gata):
          s = self._sys                 sistemul: s.mode[r] (tramvai/troleibuz/autobuz),
                                        s.vh_per_trip[r] (ore-vehicul pe cursă), s.passengers(r),
                                        s.capacity[r], s.budget_mode[mod], s.used_vehicle_hours(mod)
          st = self.k.state             st["lo"][r]: cel mai mic număr de curse permis (intervalul maxim),
                                        st["hi"][r]: cel mai mare (de max_factor ori S0)
          self.step_trips               cât se mută o dată: o cursă pe oră și pe sens = 0,25 curse/fereastră
          self.overload                 0,85

        Pentru fiecare linie plină `dst`, în ordinea din a["supraaglomerate"]:
          1. mo = s.mode[dst]; loc = st["hi"][dst] - trips[dst]. Dacă loc <= 1e-9, linia e la maxim: săriți.
          2. need = min(self.step_trips, loc) * s.vh_per_trip[dst]       (orele-vehicul de care e nevoie)
          3. BUGET LIBER: dacă pe modul mo au rămas ore-vehicul nefolosite (slack[mo] >= need - 1e-9),
             de exemplu de la o linie închisă, le dați direct liniei dst:
               mutare {"de_la": None, "la": dst, "ore_vehicul": need}; slack[mo] -= need;
               trips[dst] += need / s.vh_per_trip[dst]; continue
          4. altfel căutați SURSA: liniile r ale aceluiași mod, diferite de dst, care nu sunt pline
             (load[r] < self.overload) și au curse de dat (trips[r] - st["lo"][r] > 1e-6).
             Dacă nu există: săriți. Altfel src = cea cu încărcarea cea mai mică.
          5. cât se mută: give = min(self.step_trips, trips[src] - st["lo"][src])     (nu sub minim)
             vh = min(give * s.vh_per_trip[src], loc * s.vh_per_trip[dst])         (ore-vehicul)
             mutare {"de_la": src, "la": dst, "ore_vehicul": vh}
          6. actualizați copiile locale, ca următoarea linie plină să vadă situația nouă:
             trips[src] -= vh / s.vh_per_trip[src];  trips[dst] += vh / s.vh_per_trip[dst]
             load[src] = s.passengers(src) / (trips[src] * s.capacity[src])   (sau math.inf dacă trips[src] == 0)
        Întoarceți {"mutari": [mutările]} sau None dacă nu ați mutat nimic.
        De ce prin ore-vehicul: o cursă pe o linie lungă costă mai mult decât una pe o linie scurtă.
        Bugetul e în ore-vehicul și se păstrează pe fiecare mod (un tramvai nu merge pe o linie de autobuz).
        """
        s, st, m = self._sys, self.k.state, a["_m"]
        load = dict(m["load"])                 # copii locale: le modificați pe parcurs
        trips = dict(m["trips"])
        slack = {mo: s.budget_mode[mo] - s.used_vehicle_hours(mo) for mo in s.budget_mode}
        moves = []
        # ---- de aici scrieți voi ------------------------------------------------------
        # for dst in a["supraaglomerate"]:
        #     mo = s.mode[dst]
        #     loc = ...
        #     if loc <= 1e-9:
        #         continue
        #     need = ...
        #     if slack[mo] >= need - 1e-9:
        #         ...
        #         continue
        #     cands = [r for r in load if ...]
        #     if not cands:
        #         continue
        #     src = min(cands, key=lambda r: load[r])
        #     ...
        # return {"mutari": moves} if moves else None
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 1: completați SimpleRuleController.plan (vedeți EXERCITII/01_regula_simpla.md)")

    # ---- E ----------------------------------------------------------------------------
    def execute(self, system, action, t):
        for mv in action["mutari"]:
            if mv["de_la"] is None:
                system.trips[mv["la"]] += mv["ore_vehicul"] / system.vh_per_trip[mv["la"]]
            else:
                system.move_trip(mv["de_la"], mv["la"], mv["ore_vehicul"] / system.vh_per_trip[mv["de_la"]])

    def log(self, **entry):
        super().log(**{k: ({kk: vv for kk, vv in v.items() if not kk.startswith("_")} if isinstance(v, dict) else v)
                       for k, v in entry.items()})


class GAController(SimpleRuleController):
    """La fel ca SimpleRuleController, dar P caută alocarea întreagă de curse pe linii, pe
    fiecare mod, cu algoritmul genetic din ga_alloc.py (sau cu optimul exact, `solver: exact`).

    Prognoza cererii pentru fereastra următoare (`forecast`):
      last     ce s-a observat în fereastra care s-a încheiat (reactiv, varianta din fișă);
      profile  observația × raportul profilului istoric (K: cererea medie pe linie și fereastră
               din zilele anterioare, adică tabelul de încărcări): anticipează vârful;
      oracle   cererea reală din fereastra următoare (doar ca limită superioară, nu e realizabil).
    """

    def __init__(self, config: dict | None = None, log_path=None, log_every_step: bool = False, rng=None,
                 history: dict | None = None):
        super().__init__(config, log_path, log_every_step, rng)
        self.forecast = self.k.config.get("forecast", "last")
        self.k.state["history"] = history or {}
        self.decision_s = []

    def _forecast(self, s, r, m):
        w = s.window
        if self.forecast == "oracle":
            return s.passengers(r, w + 1)
        obs = m["pax"][r]
        if self.forecast == "profile":
            h = self.k.state["history"]
            a, b = h.get((r, w)), h.get((r, w + 1))
            if a and b:
                return obs * b / a
        return obs

    def plan(self, a, t):
        s, st, m = self._sys, self.k.state, a["_m"]
        t0 = time.perf_counter()
        routes = [r for r in s.routes if r not in s.closed]
        state = {"routes": routes, "mode": s.mode, "budget_mode": dict(s.budget_mode),
                 "D": {r: self._forecast(s, r, m) for r in routes},
                 "cap": s.capacity, "vh": s.vh_per_trip,
                 "lo": {r: math.ceil(st["lo"][r] * UNIT - 1e-9) for r in routes},
                 "hi": {r: math.floor(st["hi"][r] * UNIT + 1e-9) for r in routes},
                 "x_cur": {r: round(s.trips[r] * UNIT) for r in routes},
                 "x_s0": {r: round(st["s0"][r] * UNIT) for r in routes}}
        new = ga_alloc.allocate(state, self.k.config, self.rng)
        self.decision_s.append(time.perf_counter() - t0)
        changes = {r: round((x - state["x_cur"][r]) / UNIT * 60 / s.window_min, 2) for r, x in new.items()
                   if x != state["x_cur"][r]}
        if not changes:
            return None
        return {"curse_pe_ora_delta": changes, "cost": {k: round(v, 1) for k, v in ga_alloc.allocate.last_cost.items()},
                "_x": new}

    def execute(self, system, action, t):
        for r, x in action["_x"].items():
            system.trips[r] = x / UNIT
