"""Controllerul MAPE-K pentru coridor (GHID.md, pasul 6).

Model de pornire: examples/toy_mapek.py (are deja histerezis).
"""
from __future__ import annotations

import numpy as np

from sada.mapek import Controller

REGIMES = ("liber", "aglomerat", "blocat")

# politica implicită: regula de rulare potrivită fiecărui regim (ipoteza de lucru din GHID)
DEFAULT_POLICY = {"liber": "nasch", "aglomerat": "vdr", "blocat": "sts"}


# =====================================================================================
#  EXERCIȚIUL 2: decizia controllerului (Analyze + Plan)
#  Ghidul complet: EXERCITII/02_decizia_controllerului.md
# =====================================================================================
def next_regime(prev: str, d: float, c: dict, v: float | None = None) -> str:
    """ANALYZE: regimul nou al unui tronson: "liber", "aglomerat" sau "blocat".

    Primiți:
      prev   regimul de la fereastra anterioară ("liber", "aglomerat" sau "blocat")
      d      densitatea medie pe tronson în ultima fereastră [veh/km/bandă]
      c      pragurile din config (secțiunea controller), de exemplu:
               c["enter_dense"] = 30   intri în "aglomerat" de la 30 în sus
               c["exit_dense"]  = 25   ieși din "aglomerat" abia sub 25
               c["enter_jam"]   = 57   intri în "blocat" de la 57 în sus
               c["exit_jam"]    = 48   ieși din "blocat" abia sub 48
             și, opțional (pot lipsi din dicționar: folosiți c.get(...)):
               c["enter_jam_speed"] = 25   "blocat" și dacă viteza e <= 25 km/h
               c["exit_jam_speed"]  = 32   rămâi "blocat" cât viteza e <= 32 km/h
      v      viteza medie pe tronson [km/h], sau None dacă nu o aveți

    De ce două praguri (histerezis): dacă ați folosi un singur prag, un tronson cu
    densitatea care oscilează în jurul lui ar sări liber -> aglomerat -> liber la fiecare
    fereastră, iar controllerul ar schimba regula încontinuu. Cu două praguri, ca să
    INTRI într-un regim mai aglomerat treci de pragul mare (enter_*), dar ca să IEȘI
    din el trebuie să cobori sub pragul mic (exit_*).

    Logica, pe cazuri:
      - prev == "blocat":
            rămâi "blocat" dacă d >= exit_jam SAU viteza e încă mică (v <= exit_jam_speed);
            altfel cobori la "aglomerat" dacă d >= exit_dense, sau la "liber";
      - altfel (prev e "liber" sau "aglomerat"):
            devii "blocat" dacă d >= enter_jam SAU v <= enter_jam_speed;
            dacă prev == "aglomerat": rămâi "aglomerat" cât d >= exit_dense, altfel "liber";
            dacă prev == "liber":     devii "aglomerat" de la d >= enter_dense, altfel "liber".
    Pragurile de viteză se aplică doar dacă v nu e None ȘI pragul există în c.
    """
    # Pragurile de viteză (gata): None dacă lipsesc din config.
    js_in, js_out = c.get("enter_jam_speed"), c.get("exit_jam_speed")
    # „viteza spune blocat” (gata): True doar dacă avem și viteza, și pragul.
    slow_in = v is not None and js_in is not None and v <= js_in      # pentru intrarea în "blocat"
    slow_stay = v is not None and js_out is not None and v <= js_out  # pentru rămânerea în "blocat"

    # ---- de aici scrieți voi ------------------------------------------------------
    # Urmați cazurile din docstring, de sus în jos. Fiecare ramură se termină cu un
    # `return "liber"`, `return "aglomerat"` sau `return "blocat"`.
    #
    # if prev == "blocat":
    #     ...
    # if d >= c["enter_jam"] or slow_in:
    #     return "blocat"
    # ...
    # -------------------------------------------------------------------------------
    raise NotImplementedError(
        "Exercițiul 2: completați next_regime (vedeți EXERCITII/02_decizia_controllerului.md)")


def desired_settings(regimes: list[str], policy: dict, vsl_upstream: int = 0, vsl_vmax: int = 1):
    """PLAN: ce regulă și ce viteză maximă vrem pe fiecare tronson, după regimul lui.

    Primiți:
      regimes        lista regimurilor, câte unul pe tronson, de la intrare spre ieșire,
                     de exemplu ["liber", "liber", "aglomerat", "blocat", "liber", ...]
      policy         ce regulă se aplică în fiecare regim, de exemplu
                     {"liber": "nasch", "aglomerat": "vdr", "blocat": "sts"}
      vsl_upstream   câte tronsoane DINAINTEA unui tronson blocat primesc viteză redusă
                     (0 = fără limitare de viteză)
      vsl_vmax       viteza maximă redusă, în celule/pas (1 = 27 km/h)

    Întoarceți o pereche (rules, vmaxes), două liste cu câte un element pe tronson:
      rules[s]   = regula pentru tronsonul s, adică policy[regimes[s]]
      vmaxes[s]  = vsl_vmax pe tronsoanele de limitat, None în rest (None = viteza normală)

    Limitarea de viteză (VSL): pentru fiecare tronson s blocat, tronsoanele
    s-1, s-2, ..., s-vsl_upstream (doar cele care există, adică indice >= 0, și care NU
    sunt ele însele blocate) primesc vsl_vmax. Ideea: mașinile care vin spre coadă
    încetinesc din timp și nu se înghesuie în ea, așa că se dizolvă mai repede.
    Tronsoanele de DUPĂ coadă (s+1, ...) nu se limitează.

    Exemplu: regimes = ["liber", "liber", "liber", "blocat", "liber"], vsl_upstream = 2
      -> vmaxes = [None, vsl_vmax, vsl_vmax, None, None]
    """
    # ---- de aici scrieți voi ------------------------------------------------------
    # rules = [policy[r] for r in regimes]       # o regulă pe tronson, după regim
    # vmaxes = [None] * len(regimes)
    # if vsl_upstream:
    #     for s, r in enumerate(regimes):
    #         if r == "blocat":
    #             for u in range(..., s):        # tronsoanele din amonte; atenție la indicele 0
    #                 if regimes[u] != "blocat":
    #                     vmaxes[u] = ...
    # return rules, vmaxes
    # -------------------------------------------------------------------------------
    raise NotImplementedError(
        "Exercițiul 2: completați desired_settings (vedeți EXERCITII/02_decizia_controllerului.md)")


class TrafficController(Controller):
    """M: densitate și viteză pe tronsoane, mediate pe ultima fereastră de `window_s` secunde.
    A: regimul fiecărui tronson (liber / aglomerat / blocat), cu praguri cu histerezis.
    P: regula pentru fiecare tronson, după politică; opțional, limitare de viteză (vmax redus)
       pe tronsoanele din amontele unui tronson blocat (`vsl_upstream` tronsoane).
    E: corridor.set_rule(...) / corridor.set_vmax(...), fără oprirea simulării.
    K: regimul curent pe tronsoane (pentru histerezis), regula aplicată, jurnalul schimbărilor.
    """

    def __init__(self, config=None, log_path=None, log_every_step=False):
        super().__init__(config, log_path, log_every_step)
        c = self.k.config
        for key in ("enter_dense", "exit_dense", "enter_jam", "exit_jam"):
            if c.get(key) is None:
                raise ValueError(f"controller.{key} nu e setat în config (vedeți diagrama fundamentală)")
        if not (c["exit_dense"] < c["enter_dense"] <= c["exit_jam"] < c["enter_jam"]):
            raise ValueError("pragurile trebuie să respecte exit_dense < enter_dense <= exit_jam < enter_jam")
        self.policy = {**DEFAULT_POLICY, **(c.get("policy") or {})}
        self.vsl_upstream = int(c.get("vsl_upstream", 0) or 0)
        self.vsl_vmax = int(c.get("vsl_vmax", 1))

    # ------------------------------------------------------------ M
    def monitor(self, corridor, t):
        m = corridor.segment_measurements()
        return {"density_veh_km": np.round(np.asarray(m["density_veh_km"], float), 2),
                "speed_km_h": np.round(np.asarray(m["speed_km_h"], float), 2)}

    # ------------------------------------------------------------ A
    def analyze(self, measurements, t):
        d = measurements["density_veh_km"]
        v = measurements["speed_km_h"]
        prev = self.k.state.setdefault("regimes", ["liber"] * len(d))
        return [next_regime(prev[s], float(d[s]), self.k.config, float(v[s])) for s in range(len(d))]

    # ------------------------------------------------------------ P
    def plan(self, regimes, t):
        n = len(regimes)
        prev = self.k.state["regimes"]
        rules = self.k.state.setdefault("rules", ["nasch"] * n)
        vmaxes = self.k.state.setdefault("vmax", [None] * n)   # None = vmax nominal
        # ce vrem pe fiecare tronson: funcția din EXERCIȚIUL 2
        want_rule, want_vmax = desired_settings(list(regimes), self.policy,
                                                self.vsl_upstream, self.vsl_vmax)
        changes = []
        for s in range(n):
            if want_rule[s] != rules[s] or want_vmax[s] != vmaxes[s] or regimes[s] != prev[s]:
                ch = {"segment": s, "from": prev[s], "to": regimes[s]}
                if want_rule[s] != rules[s]:
                    ch["rule"] = want_rule[s]
                if want_vmax[s] != vmaxes[s]:
                    ch["vmax"] = want_vmax[s]
                changes.append(ch)
        self.k.state["regimes"] = list(regimes)
        # o schimbare doar de regim, fără efect asupra regulii, nu e o acțiune
        actions = [c for c in changes if "rule" in c or "vmax" in c]
        return actions or None

    # ------------------------------------------------------------ E
    def execute(self, corridor, action, t):
        for ch in action:
            s = ch["segment"]
            if "rule" in ch:
                corridor.set_rule(s, ch["rule"])
                self.k.state["rules"][s] = ch["rule"]
            if "vmax" in ch and hasattr(corridor, "set_vmax"):
                corridor.set_vmax(s, ch["vmax"] if ch["vmax"] is not None else corridor.vmax)
                self.k.state["vmax"][s] = ch["vmax"]


def action_text(action) -> str:
    """Text scurt pentru figuri și consolă: 'T4 aglomerat->vdr'."""
    if not isinstance(action, list):
        return str(action)
    parts = []
    for ch in action:
        what = ch.get("rule") or (f"vmax={ch['vmax']}" if ch.get("vmax") else "vmax nominal")
        parts.append(f"T{ch['segment']} {ch['to']}->{what}")
    return ", ".join(parts)
