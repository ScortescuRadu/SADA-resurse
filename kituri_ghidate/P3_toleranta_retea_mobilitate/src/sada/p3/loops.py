"""Analiza buclelor care se autoreplică (Langton, Byl): verificarea regulii, numărarea
replicărilor și perturbările (GHID.md, pasul 7).

Verificarea față de Golly. Fișierele de reguli din Golly conțin, pe lângă @TABLE, și
secțiunea @TREE: arborele de decizie pe care Golly îl folosește efectiv la simulare.
`tree_lookup` citește arborele și produce tabelul de tranziții pentru toate cele k^5
vecinătăți; dacă el coincide cu tabelul construit de `ca.TableCA` din @TABLE, atunci
fiecare pas al simulării noastre e identic cu pasul din Golly (aceeași funcție locală,
aplicată sincron).

Replicarea. O copie e o apariție exactă a configurației inițiale (în oricare dintre cele
4 rotații) undeva pe grilă. Buclele dintr-o colonie trec prin configurația inițială la
momente diferite (defazate cu câțiva pași), iar mama trece prin configurația inițială
rotită, în același loc. Numărăm deci buclele distincte: o copie e nouă dacă centrul ei e
la mai mult de jumătate din latura modelului de centrul oricărei copii văzute înainte. O replicare =
o buclă nouă.
Perioada de replicare e pasul la care apare primul loc nou.
"""
from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np

from .ca import RuleTable, TableCA, count_structures, read_rle


# ---- @TREE --------------------------------------------------------------------
def read_tree(path: str | Path) -> tuple[int, int, list]:
    """(n_states, n_neighbors, nodes) din secțiunea @TREE. Fiecare nod e (nivel, copii)."""
    sec, n_states, n_nb, nodes = None, None, None, []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("@"):
            sec = line.split()[0]
            continue
        if sec != "@TREE":
            continue
        if line.startswith("num_states"):
            n_states = int(line.split("=")[1])
        elif line.startswith("num_neighbors"):
            n_nb = int(line.split("=")[1])
        elif line.startswith("num_nodes"):
            pass
        else:
            vals = list(map(int, line.split()))
            nodes.append((vals[0], vals[1:]))
    if not nodes:
        raise ValueError(f"{path} nu are secțiune @TREE")
    return n_states, n_nb, nodes


def tree_lookup(path: str | Path, order: str = "NWESC") -> np.ndarray:
    """Tabelul de tranziții dat de arborele Golly, indexat ca în TableCA:
    cod = (((C·k + N)·k + E)·k + S)·k + W. `order` e ordinea în care arborele consumă
    variabilele, de la rădăcină la frunze (Golly, vecinătate von Neumann: N, W, E, S, C)."""
    k, n_nb, nodes = read_tree(path)
    if n_nb != 4:
        raise ValueError("doar vecinătatea von Neumann (4 vecini)")
    root = len(nodes) - 1
    table = np.zeros(k ** 5, dtype=np.int16)
    for C, N, E, S, W in itertools.product(range(k), repeat=5):
        val = dict(C=C, N=N, E=E, S=S, W=W)
        node = root
        for var in order:
            lvl, kids = nodes[node]
            node = kids[val[var]]
        table[(((C * k + N) * k + E) * k + S) * k + W] = node
    return table


def verify_against_tree(rule_path: str | Path) -> dict:
    """Compară tabelul din @TABLE (cititorul kitului) cu arborele Golly, pe toate vecinătățile."""
    ca = TableCA(RuleTable.from_file(rule_path))
    tree = tree_lookup(rule_path)
    diff = int((ca.table != tree).sum())
    return {"neighbourhoods": int(len(tree)), "differences": diff, "identical": diff == 0}


# ---- replicarea ---------------------------------------------------------------
def rotations(pattern: np.ndarray) -> list[np.ndarray]:
    return [np.rot90(pattern, r) for r in range(4)]


def find_copies(grid: np.ndarray, pattern: np.ndarray) -> list[tuple[int, int, int]]:
    """Pozițiile (rând, coloană, rotație) unde apare exact configurația `pattern`
    (inclusiv celulele goale din interiorul dreptunghiului). Candidații se filtrează celulă
    cu celulă, începând cu celulele nenule ale modelului, deci costul scade repede."""
    out = []
    H, W = grid.shape
    for r, p in enumerate(rotations(pattern)):
        h, w = p.shape
        if H < h or W < w:
            continue
        cells = sorted(np.ndindex(h, w), key=lambda ij: p[ij] == 0)
        i0, j0 = cells[0]
        ci, cj = np.nonzero(grid[i0:H - h + 1 + i0, j0:W - w + 1 + j0] == p[i0, j0])
        for i, j in cells[1:]:
            if not len(ci):
                break
            keep = grid[ci + i, cj + j] == p[i, j]
            ci, cj = ci[keep], cj[keep]
        out += [(int(i), int(j), r) for i, j in zip(ci, cj)]
    return out


class CopyTracker:
    """Buclele distincte văzute până acum (după centrul copiei exacte)."""

    def __init__(self, pattern: np.ndarray, min_dist: float | None = None):
        # implicit: jumătate din latura mare a modelului (7,5 celule la Langton, 2 la Byl)
        self.pattern, self.centers = pattern, []
        self.min_dist = min_dist if min_dist is not None else 0.5 * max(pattern.shape)

    def update(self, grid) -> int:
        new = 0
        for i, j, r in find_copies(grid, self.pattern):
            h, w = rotations(self.pattern)[r].shape
            c = (i + h / 2, j + w / 2)
            if all((c[0] - a) ** 2 + (c[1] - b) ** 2 > self.min_dist ** 2 for a, b in self.centers):
                self.centers.append(c)
                new += 1
        return new

    @property
    def count(self) -> int:
        return len(self.centers)


def run_colony(rule_path, pattern_path, size: int, steps: int, every_copy: int = 1,
               min_cells: int = 20, snapshots=()) -> dict:
    """Rulează o colonie din configurația inițială centrată. Întoarce seriile de timp
    (structuri, celule nenule, copii exacte) și instantaneele cerute."""
    ca = TableCA(RuleTable.from_file(rule_path))
    pat = read_rle(pattern_path)
    grid = ca.place(pat, shape=(size, size))
    tracker = CopyTracker(pat)
    tracker.update(grid)
    rows, snaps = [], {}
    if 0 in snapshots:
        snaps[0] = grid.copy()
    for t in range(1, steps + 1):
        grid = ca.step(grid)
        row = {"t": t, "structures": count_structures(grid, min_cells), "cells": int((grid > 0).sum())}
        if t % every_copy == 0:
            tracker.update(grid)
            row["distinct"] = tracker.count
        rows.append(row)
        if t in snapshots:
            snaps[t] = grid.copy()
    return {"series": rows, "snapshots": snaps, "final": grid}


def replication_events(series: list[dict]) -> list[int]:
    """Pașii la care apare o copie într-un loc nou (o replicare)."""
    best, out = 1, []
    for r in series:
        c = r.get("distinct")
        if c is not None and c > best:
            out += [r["t"]] * (c - best)
            best = c
    return out


def first_copy_time(series: list[dict]) -> int | None:
    """Pasul primei replicări (perioada de replicare)."""
    ev = replication_events(series)
    return ev[0] if ev else None


# ---- perturbările ---------------------------------------------------------------
def perturb_run(rule_path, pattern_path, size, steps, t0, cell, new_state, min_cells, reference=None):
    """O perturbare: la pasul t0 celula `cell` (rând, coloană) primește starea `new_state`.
    Întoarce metricile la final și comparația cu rularea neperturbată."""
    ca = TableCA(RuleTable.from_file(rule_path))
    pat = read_rle(pattern_path)
    grid = ca.place(pat, shape=(size, size))
    tracker = CopyTracker(pat)
    tracker.update(grid)
    for t in range(1, steps + 1):
        if t == t0 + 1:
            grid = grid.copy()
            grid[cell] = new_state
        grid = ca.step(grid)
        tracker.update(grid)
    return {"structures": count_structures(grid, min_cells), "cells": int((grid > 0).sum()),
            "copies": tracker.count - 1,
            "identical_to_reference": bool(reference is not None and np.array_equal(grid, reference))}


def classify(res: dict, ref: dict) -> str:
    """Categoriile rezultatului unei perturbări, față de rularea neperturbată."""
    if res["identical_to_reference"]:
        return "refăcută complet"
    if res["copies"] >= ref["copies"]:
        return "replicare completă (colonie modificată)"
    if res["copies"] >= 1:
        return "replicare parțială"
    if res["cells"] == 0:
        return "dispariție"
    if res["cells"] > 2 * ref.get("cells0", 0):
        return "creștere haotică (fără copii)"
    return "replicare oprită"
