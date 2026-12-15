"""Modelul Nagel–Schreckenberg (NaSch): regulile de mișcare și inelul pe care le testați.

EXERCIȚIUL 1 e în acest fișier: funcția `nasch_velocities`, mai jos. Ghidul complet e
în EXERCITII/01_regulile_de_miscare.md. Tot restul e gata: inelul (`RingRoad`) și
coridorul (`corridor.py`) apelează funcția voastră la fiecare pas, deci odată ce o
scrieți, mașinile din vizualizare se mișcă după regulile voastre.

Convenții:
  - pozițiile sunt indici de celule 0..L-1, vitezele sunt în celule/pas;
  - `self.pos` e mereu sortat crescător, iar `self.vel[i]` e viteza vehiculului
    de la `self.pos[i]`; vehiculul din fața lui i este i+1 (cu ocolire la capăt);
  - inelul are condiții la limită periodice: ce iese în dreapta intră în stânga.
"""
from __future__ import annotations

import numpy as np

RULES = ("nasch", "vdr", "sts")


# =====================================================================================
#  EXERCIȚIUL 1: regulile de mișcare
# =====================================================================================
def nasch_velocities(v, gaps, vmax, p, p0, rule, blocked_before, rng):
    """Vitezele noi ale tuturor vehiculelor, după regulile NaSch, calculate DEODATĂ.

    Primiți (toți vectorii au aceeași lungime n = numărul de vehicule):
      v               vitezele de acum, în celule/pas (numere întregi 0..vmax)
      gaps            câte celule libere are fiecare vehicul în față
      vmax            viteza maximă: un număr sau un vector (pe coridor, fiecare tronson
                      poate avea alt vmax, de exemplu când controllerul limitează viteza)
      p               probabilitatea de încetinire aleatoare (de exemplu 0,3)
      p0              probabilitatea de încetinire pentru vehiculele OPRITE, la regula "vdr"
      rule            regula: "nasch", "vdr" sau "sts"; un text sau un vector de texte
                      (pe coridor, fiecare vehicul are regula tronsonului în care se află)
      blocked_before  True pentru vehiculele care la pasul anterior au stat blocate
                      (viteză 0 și nicio celulă liberă în față); îl folosește "sts"
      rng             generatorul de numere aleatoare (np.random.Generator)

    Întoarceți o pereche (v_nou, blocat):
      v_nou           vitezele noi (vector de întregi)
      blocat          True unde v_nou == 0 și gaps == 0 (vehiculul stă blocat acum);
                      la pasul următor devine `blocked_before`

    Regulile, în ordine (GHID.md, pașii 1 și 4):
      1. accelerare:           v <- min(v + 1, vmax)
         la "sts" (slow-to-start): un vehicul care era blocat (blocked_before) și acum
         are loc în față (gaps > 0) mai stă un pas pe loc: v <- 0
      2. frânare:              v <- min(v, gaps)           ca să nu intre în cel din față
      3. încetinire aleatoare: cu probabilitatea p, v <- max(v - 1, 0)
         la "vdr": vehiculele care ERAU oprite la începutul pasului (v vechi == 0)
         folosesc p0 în loc de p
    Deplasarea (regula 4) NU se face aici: o fac apelanții (inelul și coridorul).

    Atenție:
      - totul se calculează din vitezele VECHI, pentru toate vehiculele deodată
        (actualizare paralelă). Nu mutați vehiculele unul câte unul.
      - folosiți EXACT UN apel rng.random(n) pentru încetinirea aleatoare, ca rezultatele
        să depindă doar de seed (și să se potrivească cu testele).
      - nu folosiți bucle for pe vehicule: cu np.minimum, np.maximum și np.where
        totul ține câteva rânduri și merge repede pe mii de vehicule.
    """
    # Pregătirea intrărilor (gata): vectori NumPy de aceeași lungime.
    v_old = np.asarray(v, dtype=int)
    gaps = np.asarray(gaps, dtype=int)
    n = len(v_old)
    vmax = np.broadcast_to(np.asarray(vmax), (n,))
    rule = np.broadcast_to(np.asarray(rule), (n,))
    blocked_before = np.broadcast_to(np.asarray(blocked_before, dtype=bool), (n,))

    # ---- de aici scrieți voi ------------------------------------------------------
    #
    # 1. Accelerare. Pornind de la v_old, fiecare vehicul crește cu 1, dar nu peste vmax.
    #    Indiciu: np.minimum(a, b) ia minimul element cu element.
    #
    #    v = ...
    #
    #    Slow-to-start: unde rule == "sts" ȘI blocked_before ȘI gaps > 0, viteza rămâne 0.
    #    Indiciu: np.where(condiție, valoare_dacă_da, valoare_dacă_nu); condițiile se
    #    combină cu & (și), nu cu `and`.
    #
    #    v = np.where(..., 0, v)
    #
    # 2. Frânare: viteza nu poate depăși distanța liberă din față.
    #
    #    v = ...
    #
    # 3. Încetinire aleatoare. Întâi probabilitatea fiecărui vehicul:
    #    p0 unde rule == "vdr" și v_old == 0, altfel p.
    #
    #    prob = np.where(..., p0, p)
    #
    #    Apoi un singur apel rng.random(n) dă n numere între 0 și 1; vehiculul încetinește
    #    dacă numărul lui e sub prob. Încetinirea scade viteza cu 1, dar nu sub 0.
    #
    #    incetineste = rng.random(n) < prob
    #    v = np.where(incetineste, ..., v)
    #
    # 4. Cine e blocat acum: viteză 0 și nicio celulă liberă în față.
    #
    #    blocat = ...
    #
    # return v, blocat
    # -------------------------------------------------------------------------------
    raise NotImplementedError(
        "Exercițiul 1: completați nasch_velocities (vedeți EXERCITII/01_regulile_de_miscare.md)")


class RingRoad:
    def __init__(self, length: int = 1000, density: float = 0.2, vmax: int = 2, p: float = 0.3,
                 p0: float | None = None, rule: str = "nasch", rng: np.random.Generator | None = None):
        if rule not in RULES:
            raise ValueError(f"rule trebuie să fie una dintre {RULES}")
        self.rng = rng if rng is not None else np.random.default_rng()
        self.L = int(length)
        self.vmax, self.p, self.rule = int(vmax), float(p), rule
        self.p0 = float(p0) if p0 is not None else float(p)   # folosit de VDR
        n = max(1, int(round(density * self.L)))
        self.pos = np.sort(self.rng.choice(self.L, size=n, replace=False))
        self.vel = np.zeros(n, dtype=int)
        # pentru slow-to-start: vehiculele blocate la pasul anterior (v = 0 și gap = 0)
        self.blocked_before = np.zeros(n, dtype=bool)
        self.t = 0

    # ------------------------------------------------------------ ajutoare
    @property
    def n(self) -> int:
        return len(self.pos)

    def gaps(self) -> np.ndarray:
        """Numărul de celule libere până la vehiculul din față, pentru fiecare vehicul."""
        if self.n == 1:
            return np.array([self.L - 1])
        ahead = np.roll(self.pos, -1)
        return (ahead - self.pos - 1) % self.L

    def occupancy(self) -> np.ndarray:
        """Un rând al diagramei spațiu-timp: -1 pentru celulă goală, altfel viteza."""
        row = np.full(self.L, -1, dtype=int)
        row[self.pos] = self.vel
        return row

    @property
    def density(self) -> float:
        return self.n / self.L

    @property
    def mean_speed(self) -> float:
        return float(self.vel.mean())

    @property
    def flow(self) -> float:
        """Flux = densitate × viteză medie [vehicule/celulă/pas × celule/pas]."""
        return self.density * self.mean_speed

    # ------------------------------------------------------------ dinamica
    def step(self) -> None:
        """Un pas de timp pe inel (gata): vitezele noi din `nasch_velocities`, apoi
        deplasarea tuturor vehiculelor deodată și reordonarea după poziție."""
        gaps = self.gaps()
        v, blocked = nasch_velocities(self.vel, gaps, self.vmax, self.p, self.p0,
                                      self.rule, self.blocked_before, self.rng)
        # 4. deplasare (paralel) și reordonare, ca vecinul din față să fie mereu i+1
        pos = (self.pos + v) % self.L
        order = np.argsort(pos, kind="stable")
        self.pos, self.vel, self.blocked_before = pos[order], np.asarray(v)[order], np.asarray(blocked)[order]
        self.t += 1
