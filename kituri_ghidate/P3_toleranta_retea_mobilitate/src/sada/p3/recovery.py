"""Recuperarea ierarhică pe trei nivele, ca buclă MAPE-K (GHID.md, pasul 6).

EXERCIȚIUL 2 e în acest fișier: metoda `decide_pair` a lui HierarchicalRecovery (decizia pentru
o pereche afectată). Ghidul complet e în EXERCITII/02_recuperarea_pe_niveluri.md.

Nivelul 1, detecție:   ce perechi OD au rute care conțin muchii căzute? Se folosește un
                       index invers (stradă -> perechile care trec pe ea), deci costul
                       depinde de numărul de muchii căzute, nu de mărimea rețelei.
Nivelul 2, corecție:   comută pe prima rută de rezervă precalculată care e intactă.
Nivelul 3, degradare:  dacă nici rezervele nu merg, recalculează drumul pe graful avariat:
                       întâi perechile prioritare (mereu), apoi celelalte, cât permite bugetul
                       de recalculări pe ciclu. Capacitatea rămasă e modelată ca limită pe
                       numărul de perechi deviate pe aceeași stradă
                       (doar perechile care nu treceau oricum pe acolo), proporțional cu
                       numărul de benzi. Perechile prioritare (urgențe) nu sunt
                       oprite de limită, dar încărcarea lor se numără.

Un **pas de simulare** = un ciclu complet al buclei (M, A, P, E). Timpul de recuperare se
măsoară în cicluri (vedeți experiments.py).

Variantele (parametrul `levels`):
    level2   fără nivelul 1 (fiecare ciclu verifică toate rutele) și fără nivelul 3;
    all      nivelurile 1, 2 și 3;
    oracle   referința „recalculare totală”: fiecare pereche afectată primește drumul minim
             pe graful avariat, fără buget și fără limită de capacitate (cel mai bun caz
             pentru conectivitate, cel mai scump ca timp de calcul).
"""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import networkx as nx
import pandas as pd

from sada.mapek import Controller

from .graph_io import node_key


@dataclass
class NetworkState:
    """Starea rețelei pe care o gestionează controllerul (gata de folosit).

    G          graful intact (nu se modifică; muchiile căzute sunt doar marcate)
    pairs      perechile OD (DataFrame cu origin, destination, priority)
    routes     dicționarul din routes.precompute: {(o, d): {"primary": [...], "backup": [...] | None, ...}}
    failed     toate muchiile căzute, ca (u, v, cheie)
    new_failures  muchiile căzute de la ultimul ciclu al controllerului (le goliți voi după M)
    current    ruta folosită acum de fiecare pereche (listă de noduri) sau None dacă nu e servită
    level      nivelul care servește perechea: 0 = ruta principală, 2 = rezerva, 3 = recalculată (prioritar)
    """
    G: nx.MultiDiGraph
    pairs: pd.DataFrame
    routes: dict
    failed: set = field(default_factory=set)
    new_failures: set = field(default_factory=set)
    current: dict = field(default_factory=dict)
    level: dict = field(default_factory=dict)

    def __post_init__(self):
        for od, r in self.routes.items():
            self.current.setdefault(od, r["primary"])
            self.level.setdefault(od, 0)

    def od_keys(self):
        """Perechile ca tuple de chei de noduri din graf, cu indicatorul de prioritate."""
        out = []
        for _, r in self.pairs.iterrows():
            out.append(((node_key(self.G, r["origin"]), node_key(self.G, r["destination"])), bool(r.get("priority", False))))
        return out

    def fail(self, edges) -> None:
        edges = set(map(tuple, edges))
        self.new_failures |= edges - self.failed
        self.failed |= edges

    def view(self):
        """Graful fără muchiile căzute (o vedere, fără copiere)."""
        return nx.restricted_view(self.G, nodes=[], edges=list(self.failed))

    def route_ok(self, route) -> bool:
        """Adevărat dacă între fiecare două noduri consecutive există cel puțin o muchie necăzută."""
        if not route:
            return False
        for u, v in zip(route[:-1], route[1:]):
            keys = self.G[u][v].keys() if self.G.is_multigraph() else [None]
            if all(((u, v, k) if k is not None else (u, v)) in self.failed for k in keys):
                return False
        return True

    def served_share(self, priority_only: bool = False) -> float:
        prio = dict(self.od_keys())
        ods = [od for od in self.current if (prio.get(od, False) or not priority_only)]
        if not ods:
            return float("nan")
        return sum(1 for od in ods if self.route_ok(self.current[od])) / len(ods)


def _lanes(d: dict) -> int:
    """Numărul de benzi al unei muchii OSM (`lanes` poate fi '2', '2;3' sau o listă); implicit 1."""
    raw = d.get("lanes")
    toks = raw if isinstance(raw, list) else str(raw).strip("[]").replace("'", "").replace(";", ",").split(",")
    vals = []
    for tok in toks:
        try:
            vals.append(int(float(tok)))
        except ValueError:
            pass
    return max(1, min(vals)) if vals else 1


def street_lanes(G, u, v) -> int:
    """Benzile tronsonului u→v (cel mai mare număr dintre muchiile paralele)."""
    return max(_lanes(d) for d in G[u][v].values()) if G.is_multigraph() else _lanes(G[u][v])


class HierarchicalRecovery(Controller):
    """M: muchiile căzute de la ultimul ciclu, componentele tare conexe.
    A: perechile afectate; tipul defectului (izolat / aleator / țintit / în grup).
    P: nivelul de răspuns pentru fiecare pereche afectată (2 sau 3) și ruta nouă.
    E: actualizează rutele curente; marchează perechile în serviciu degradat.
    K: rutele principale și de rezervă (routes.precompute), indexul stradă -> perechi,
       încărcarea străzilor cu perechi rerutate, perechile în așteptare, jurnalul.
    """

    def __init__(self, config: dict | None = None, log_path=None, log_every_step: bool = False,
                 levels: str = "all", importance: dict | None = None):
        super().__init__(config, log_path, log_every_step)
        rc = (config or {}).get("recovery", {})
        if levels not in ("level2", "all", "oracle"):
            raise ValueError(f"levels necunoscut: {levels}")
        self.levels = levels
        self.use_index = levels in ("all", "oracle")
        self.budget = int(rc.get("level3_budget", 30))
        self.capacity = rc.get("edge_capacity", 10)          # perechi deviate pe bandă; None = fără limită
        self.scope = rc.get("level3_scope", "all")          # all | priority
        self.weight = (config or {}).get("od", {}).get("weight", "length")
        self.importance = importance or {}
        self.k.state.update(index=None, load=Counter(), pending=[], resolved=Counter(),
                            detect_checks=0, time_s=Counter())
        self._net = None

    # ---- K: indexul stradă -> perechi --------------------------------------
    def _init_knowledge(self, net):
        idx = defaultdict(set)
        for od, r in net.current.items():
            for e in zip(r[:-1], r[1:]) if r else ():
                idx[e].add(od)
        self.k.state["index"] = idx
        self.k.state["prim"] = {od: set(zip(r["primary"][:-1], r["primary"][1:])) for od, r in net.routes.items()}
        self.k.state["cap"] = {(u, v): street_lanes(net.G, u, v) for u, v in set(net.G.edges())}
        self.k.state["prio"] = {od: bool(net.routes.get(od, {}).get("priority", False)) for od in net.current}
        if not any(self.k.state["prio"].values()):
            self.k.state["prio"].update({od: p for od, p in net.od_keys() if od in net.current})
        if self.importance:
            vals = list(self.importance.values())
            self.k.state["imp_mean"] = sum(vals) / len(vals)
        xs = [d.get("x") for _, d in net.G.nodes(data=True)]
        if all(x is not None for x in xs):
            import numpy as np
            xy = np.array([[d["x"], d["y"]] for _, d in net.G.nodes(data=True)], float)
            self.k.state["spread"] = float(np.mean(np.linalg.norm(xy - xy.mean(0), axis=1)))

    def _index_route(self, od, route, add: bool):
        idx = self.k.state["index"]
        for e in zip(route[:-1], route[1:]) if route else ():
            (idx[e].add if add else idx[e].discard)(od)

    # ---- M ------------------------------------------------------------------
    def monitor(self, network, t):
        t0 = time.perf_counter()
        self._net = network
        if self.k.state["index"] is None:
            self._init_knowledge(network)
        new = set(network.new_failures)
        network.new_failures.clear()
        self.k.state["_new"] = new
        comps = None
        if new:
            comps = nx.number_strongly_connected_components(network.view()) if network.G.is_directed() \
                else nx.number_connected_components(network.view())
        self.k.state["time_s"]["M"] += time.perf_counter() - t0
        return {"muchii_noi": len(new), "muchii_cazute": len(network.failed), "componente": comps}

    # ---- A ------------------------------------------------------------------
    def _failure_type(self, new) -> str | None:
        if not new:
            return None
        if len(new) <= 2:
            return "izolat"
        G = self._net.G
        spread = self.k.state.get("spread")
        if spread:
            import numpy as np
            mid = np.array([[(G.nodes[u]["x"] + G.nodes[v]["x"]) / 2, (G.nodes[u]["y"] + G.nodes[v]["y"]) / 2]
                            for u, v, *_ in new])
            if np.mean(np.linalg.norm(mid - mid.mean(0), axis=1)) < 0.35 * spread:
                return "în grup"
        if self.importance and self.k.state.get("imp_mean"):
            ratio = sum(self.importance.get(e, 0.0) for e in new) / len(new) / self.k.state["imp_mean"]
            if ratio > 3:
                return "țintit"
        return "aleator"

    def analyze(self, m, t):
        t0 = time.perf_counter()
        net, new = self._net, self.k.state["_new"]
        if self.use_index:
            cand = set()
            for u, v, *_ in new:
                cand |= self.k.state["index"].get((u, v), set())
            checked = len(cand)
        else:   # fără nivelul 1: se verifică toate rutele servite
            cand = {od for od, lv in net.level.items() if lv != -1} if new else set()
            checked = len(cand)
        self.k.state["detect_checks"] += checked
        affected = [od for od in cand if not net.route_ok(net.current[od])]
        pending = [od for od in self.k.state["pending"] if od not in set(affected)]
        prio = self.k.state["prio"]
        work = sorted(set(affected) | set(pending), key=lambda od: (not prio.get(od, False), str(od)))
        self.k.state["time_s"]["A"] += time.perf_counter() - t0
        if not work:
            return None
        return {"tip_defect": self._failure_type(new), "rute_verificate": checked,
                "perechi_afectate": len(affected), "absorbite": len(cand) - len(affected),
                "prioritare_afectate": sum(prio.get(od, False) for od in affected),
                "in_asteptare": len(pending), "_work": work}

    # ---- P ------------------------------------------------------------------
    def _weight_fn(self, failed, load, own=frozenset(), use_cap: bool = True):
        """Ponderea pentru Dijkstra pe graful avariat: None (muchie ascunsă) dacă toate muchiile
        dintre u și v au căzut sau dacă strada e plină cu perechi deviate (în afara rutei
        principale `own` a perechii care se rerutează)."""
        w, lanes = self.weight, self.k.state["cap"]
        cap = self.capacity if use_cap else None

        def fn(u, v, d):
            best = None
            for k, dd in d.items():
                if (u, v, k) not in failed:
                    x = dd.get(w, 1.0)
                    best = x if best is None or x < best else best
            if best is None or (cap and (u, v) not in own and load[(u, v)] >= cap * lanes.get((u, v), 1)):
                return None
            return best
        return fn

    def _fits(self, load, od, route) -> bool:
        """Încape ruta de rezervă în capacitatea rămasă? (nivelul 2 respectă aceeași limită)"""
        if not self.capacity or self.levels == "oracle":
            return True
        own, lanes = self.k.state["prim"].get(od, set()), self.k.state["cap"]
        return all(e in own or load[e] < self.capacity * lanes.get(e, 1) for e in zip(route[:-1], route[1:]))

    def _load(self, load, od, route, sign: int):
        """Încărcarea suplimentară: doar tronsoanele care nu sunt pe ruta principală a perechii."""
        own = self.k.state["prim"].get(od, set())
        for e in zip(route[:-1], route[1:]) if route else ():
            if e not in own:
                load[e] += sign

    # ===================================================================================
    #  EXERCIȚIUL 2: decizia pentru o pereche afectată (nivelurile 2 și 3)
    # ===================================================================================
    def decide_pair(self, od, load, budget: int):
        """Ce facem cu perechea `od` = (origine, destinație), a cărei rută curentă a căzut.

        Întoarceți un triplet (nivel, ruta, buget_ramas):
          nivel = 2           perechea trece pe o rută de REZERVĂ precalculată (ruta = acea rută)
          nivel = 3           perechea primește un drum NOU, calculat pe graful avariat (ruta = drumul)
          nivel = -1          perechea rămâne fără serviciu (ruta = None)
          nivel = "asteapta"  nu mai e buget de recalculări în ciclul ăsta; perechea se reia la
                              ciclul următor (ruta = None)
          buget_ramas         câte recalculări (nivel 3) mai sunt permise în ciclul ăsta, pentru
                              perechile NEprioritare

        Ce aveți la îndemână (gata):
          net = self._net                       starea rețelei
          r = net.routes[od]                    rutele precalculate ale perechii (din exercițiul 1):
              r["alternatives"]                 lista rutelor de rezervă, în ordinea în care se încearcă
                                                (poate fi goală; la unele variante, mai multe)
          net.current[od]                       ruta folosită ACUM (cea care tocmai a căzut, de obicei)
          net.route_ok(ruta)                    True dacă ruta nu are nicio stradă căzută
          prio = self.k.state["prio"].get(od, False)    True pentru perechile spre spitale
          self._fits(load, od, ruta)            True dacă ruta mai încape în capacitatea străzilor
                                                (cel mult 10 perechi deviate pe bandă)
          self.levels                           varianta: "all" (nivelurile 1–3) sau "level2" (fără nivelul 3)
          self.scope                            "all" sau "priority" (nivelul 3 doar pentru prioritare)
          self._weight_fn(net.failed, load, own, use_cap)   ponderea pentru Dijkstra pe graful avariat
                                                (ascunde străzile căzute și pe cele pline)

        Logica, în ordine (ierarhia: încercați întâi soluția cea mai ieftină):
          1. NIVELUL 2. Căutați PRIMA alternativă x din r["alternatives"] care:
               - nu e chiar ruta curentă (x is not net.current[od]),
               - e intactă (net.route_ok(x)),
               - și (prio SAU self._fits(load, od, x)): urgențele nu sunt oprite de capacitate.
             Dacă există: întoarceți (2, x, budget).
          2. Fără nivelul 3: dacă self.levels == "level2", sau
             (self.scope == "priority" și perechea NU e prioritară):
             întoarceți (-1, None, budget).
          3. Bugetul: pentru o pereche NEprioritară, dacă budget <= 0 întoarceți
             ("asteapta", None, budget); altfel o recalculare consumă o unitate: budget -= 1.
             Perechile prioritare nu consumă din buget.
          4. NIVELUL 3. Drumul minim pe graful avariat:
               own = self.k.state["prim"].get(od, set())      # tronsoanele rutei principale a perechii
               fn = self._weight_fn(net.failed, load, own, use_cap=not prio)
               p = nx.dijkstra_path(net.G, od[0], od[1], weight=fn)
             Dacă networkx aruncă nx.NetworkXNoPath, nu există drum: p = None.
             Întoarceți (3, p, budget) dacă p există, altfel (-1, None, budget).
             Atenție: bugetul rămâne consumat și când nu găsiți drum (ați încercat).
        """
        net = self._net
        r = net.routes[od]
        prio = self.k.state["prio"].get(od, False)
        # ---- de aici scrieți voi ------------------------------------------------------
        # alts = r.get("alternatives") or ([r["backup"]] if r.get("backup") else [])
        #
        # 1. nivelul 2
        # for x in alts:
        #     if ...:
        #         return 2, x, budget
        #
        # 2. fără nivelul 3
        # if ...:
        #     return -1, None, budget
        #
        # 3. bugetul
        # if not prio:
        #     ...
        #
        # 4. nivelul 3
        # ...
        # -------------------------------------------------------------------------------
        raise NotImplementedError(
            "Exercițiul 2: completați decide_pair (vedeți EXERCITII/02_recuperarea_pe_niveluri.md)")

    # ---- P (gata: aplică decide_pair pe fiecare pereche și ține evidența) --------------
    def plan(self, a, t):
        if a is None:
            return None
        t0 = time.perf_counter()
        load = Counter(self.k.state["load"])
        ops, pending, budget = [], [], self.budget
        n2 = n3 = nx_ = 0
        oracle_paths = self._oracle(a["_work"]) if self.levels == "oracle" else None
        for od in a["_work"]:
            if oracle_paths is not None:                  # referința „recalculare totală”
                p = oracle_paths.get(od)
                ops.append((3, od, p) if p else (-1, od, None))
                n3, nx_ = n3 + bool(p), nx_ + (not p)
                continue
            nivel, ruta, budget = self.decide_pair(od, load, budget)
            if nivel == "asteapta":
                pending.append(od)
                continue
            ops.append((nivel, od, ruta if nivel in (2, 3) else None))
            if nivel in (2, 3):
                self._load(load, od, ruta, +1)
            n2 += nivel == 2
            n3 += nivel == 3
            nx_ += nivel == -1
        self.k.state["time_s"]["P"] += time.perf_counter() - t0
        # _ops și _pending sunt consumate de execute; în jurnal rămân doar numerele
        return {"nivel2": n2, "nivel3": n3, "fara_serviciu": nx_, "amanate": len(pending),
                "_ops": ops, "_pending": pending}

    def _oracle(self, work) -> dict:
        """Drumul minim pe graful avariat pentru toate perechile, un Dijkstra pe origine."""
        net, out = self._net, {}
        cap, self.capacity = self.capacity, None          # referința nu are limită de capacitate
        fn = self._weight_fn(net.failed, Counter())
        self.capacity = cap
        by_o = defaultdict(list)
        for o, d in work:
            by_o[o].append(d)
        for o, ds in by_o.items():
            _, paths = nx.single_source_dijkstra(net.G, o, weight=fn)
            for d in ds:
                out[(o, d)] = paths.get(d)
        return out

    # ---- E ------------------------------------------------------------------
    def execute(self, network, action, t):
        t0 = time.perf_counter()
        load = self.k.state["load"]
        for lvl, od, route in action.pop("_ops"):
            old = network.current.get(od)
            self._load(load, od, old, -1)
            self._index_route(od, old, add=False)
            network.current[od] = route
            network.level[od] = lvl
            self._index_route(od, route, add=True)
            self._load(load, od, route, +1)
            self.k.state["resolved"][lvl] += 1
        self.k.state["pending"] = action.pop("_pending")
        self.k.state["time_s"]["E"] += time.perf_counter() - t0

    # ---- jurnalul: fără listele interne (cheile care încep cu „_”) ----------
    def log(self, **entry) -> None:
        super().log(**{k: ({kk: vv for kk, vv in v.items() if not kk.startswith("_")}
                           if isinstance(v, dict) else v) for k, v in entry.items()})
