"""Acoperirea: ponderea populației la cel mult 400 m de o stație cu interval de
cel mult 20 de minute (GHID.md, pasul 6). Proiecția stațiilor în metri: gtfs_io.stops_xy(feed).

Distanța e în linie dreaptă, deci subestimează drumul real pe jos (limită de spus în raport).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree


def covered_mask(population_points, stops_ok_xy, radius_m: float = 400.0) -> np.ndarray:
    """Pentru fiecare punct de populație: există o stație bine deservită la ≤ radius_m?"""
    if len(stops_ok_xy) == 0:
        return np.zeros(len(population_points), bool)
    tree = cKDTree(np.asarray(stops_ok_xy[["x_m", "y_m"]], float))
    d, _ = tree.query(np.asarray(population_points[["x_m", "y_m"]], float), distance_upper_bound=radius_m)
    return np.isfinite(d) & (d <= radius_m)


def coverage_share(population_points, stops_ok_xy, radius_m: float = 400.0) -> float:
    """population_points: DataFrame cu x_m, y_m, population. stops_ok_xy: stațiile
    cu interval ≤ 20 min, cu x_m, y_m. Întoarce ponderea populației acoperite."""
    pop = np.asarray(population_points["population"], float)
    if pop.sum() == 0:
        return float("nan")
    return float(pop[covered_mask(population_points, stops_ok_xy, radius_m)].sum() / pop.sum())


def coverage_by_zone(population_points, stops_ok_xy, radius_m: float = 400.0) -> dict:
    """Ponderea acoperită pe zone (coloana `zone` din punctele de populație)."""
    pts = population_points.dropna(subset=["zone"]) if "zone" in population_points else population_points
    m = covered_mask(pts, stops_ok_xy, radius_m)
    df = pd.DataFrame({"zone": pts["zone"].to_numpy(), "pop": pts["population"].to_numpy(float), "ok": m})
    g = df.groupby("zone").apply(lambda x: x["pop"][x["ok"]].sum() / x["pop"].sum() if x["pop"].sum() else np.nan,
                                 include_groups=False)
    return g.to_dict()


def well_served_stops(stop_routes: pd.DataFrame, headway_by_route: dict, max_headway_min: float = 20.0,
                      closed=()) -> pd.DataFrame:
    """Stațiile prin care trece cel puțin o linie deschisă cu intervalul ≤ max_headway_min.
    `headway_by_route` suprascrie intervalul S0 pentru liniile controlate."""
    hw = stop_routes["route_id"].map(headway_by_route).fillna(stop_routes["headway_min"])
    ok = (hw <= max_headway_min + 1e-6) & ~stop_routes["route_id"].isin(set(closed))
    return stop_routes[ok].drop_duplicates("stop_id")
