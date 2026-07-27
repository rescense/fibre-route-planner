from __future__ import annotations
import networkx as nx
from typing import Any, Dict, List
from shapely.geometry import Point, LineString
from shapely.strtree import STRtree


def _hit_to_index(hit, geoms: List) -> int:
    """
    Normalise an STRtree query result to a list index.

    Shapely 2.x returns integer indices; Shapely 1.8 returns geometry objects.
    Centralising this here avoids the same isinstance check being duplicated
    across cable.py and civils.py.
    """
    return int(hit) if not hasattr(hit, "geom_type") else geoms.index(hit)


def attach_point_assets_to_nodes(
    G,
    assets: List[Dict[str, Any]],
    tol: float = 2.0,
    key: str = "assets",
):
    """
    Attach point assets (joints, cabinets) to the nearest civils graph node within tol.

    Assets that fall more than tol metres from every node are silently dropped —
    this handles DXF assets placed slightly off the duct network without crashing.

    Stores each matched asset under G.nodes[node_id][key] as a list so a single
    node can host multiple joints (e.g. a shared chamber with two splitter boxes).
    """
    node_ids = [n for n in G.nodes()]
    node_pts = [Point(G.nodes[n]["x"], G.nodes[n]["y"]) for n in node_ids]
    if not node_pts:
        return G

    # Build spatial index over all graph nodes
    tree = STRtree(node_pts)

    # For each asset, find the nearest node within tolerance and attach
    for a in assets:
        p = a["pt"]
        hits = tree.query(p.buffer(tol))
        if len(hits) == 0:
            continue  # asset too far from any node - skip silently

        best_i, best_d = None, float("inf")
        for h in hits:
            idx = _hit_to_index(h, node_pts)
            d = p.distance(node_pts[idx])
            if d < best_d:
                best_d = d
                best_i = idx

        if best_i is None or best_d > tol:
            continue

        nid = node_ids[best_i]
        G.nodes[nid].setdefault(key, []).append(a)

    return G


def _nearest_civils_node(G, p: Point, tol: float):
    """
    Find the nearest civils graph node to p within tol.

    Used to anchor real-world cable geometry onto the civils network so we can
    reason about fibre routes topologically rather than purely geometrically.
    Brute-force iteration is acceptable for graph sizes typical of a single
    planning area (a few thousand nodes).

    Returns the node ID if within tolerance, otherwise None.
    """
    best, best_d = None, float("inf")
    for n, d in G.nodes(data=True):
        dist = p.distance(Point(d["x"], d["y"]))
        if dist < best_d:
            best, best_d = n, dist
    return best if best_d <= tol else None


def mark_existing_fibre_topological(
    G,
    cables,
    snap_tol_node=2.0,
    weight_key="length",
    flag="existing_fibre",
    count_key="existing_fibre_count",
):
    """
    Mark civils edges likely to contain installed fibre based on existing cable geometries.

    Rather than checking geometric proximity of cables to edges (which is sensitive
    to drawing inaccuracies), this infers the route topologically:
      1. Snap each cable's endpoints to the nearest civils nodes.
      2. Compute the shortest physical path between those nodes.
      3. Mark every edge along that path as carrying existing fibre.

    The assumption is that installed fibre follows the lowest-cost civils route,
    which holds well enough for penalty-based routing purposes even when the real
    pull route isn't recorded precisely.
    """
    # Reset all existing fibre flags before re-evaluating
    for u, v in G.edges():
        G.edges[u, v][flag] = False
        G.edges[u, v][count_key] = 0

    # For each existing cable, snap endpoints to the graph and infer the route topologically
    for c in cables:
        ls: LineString = c["geom"]
        if ls.length == 0:
            continue  # degenerate geometry, skip

        # Snap cable endpoints to nearest civils nodes
        na = _nearest_civils_node(G, Point(ls.coords[0]), tol=snap_tol_node)
        nb = _nearest_civils_node(G, Point(ls.coords[-1]), tol=snap_tol_node)
        if na is None or nb is None or na == nb:
            continue  # cable off-network or too short to span two nodes

        # Assume fibre follows the shortest civils path between those nodes
        try:
            path = nx.shortest_path(G, na, nb, weight=weight_key)
        except nx.NetworkXNoPath:
            continue  # cable likely crosses a disconnected subgraph

        # Mark edges along the inferred route
        for u, v in zip(path, path[1:]):
            G.edges[u, v][flag] = True
            G.edges[u, v][count_key] += 1  # track how many cables share this span

    return G


def apply_existing_fibre_discount(G, mult=0.3, flag="existing_fibre", weight_key="weight"):
    """
    Reduce routing cost on edges that already carry installed fibre.

    Where fibre already exists it can be spliced into directly, avoiding the
    need to blow and terminate a new cable over that span.  The discount
    encourages the router to route through those edges without forcing it
    (mult < 1 but > 0).  The original weight is preserved in 'base_weight'
    so the discount can be re-applied idempotently.
    """
    for u, v, data in G.edges(data=True):
        data.setdefault("base_weight", data.get(weight_key, 0.0))
        data[weight_key] = data["base_weight"] * (mult if data.get(flag) else 1.0)
    return G


def cable_endpoints_to_nearest_assets(
    cables: List[Dict[str, Any]],
    asset_points: List[Point],
    tol: float = 2.0,
) -> List[Dict[str, Any]]:
    """
    Snap cable start/end points to the nearest known asset (joint or cabinet) within tol.

    DXF cables are often drawn slightly short of the joint symbol they connect to.
    Snapping before topological fibre inference ensures the cable endpoint maps to
    the same graph node as the joint, producing correct fibre-coverage marks.

    Returns a new list of cable dicts with 'geom' updated; all other metadata is preserved.
    """
    if not asset_points:
        return cables

    # Build spatial index over asset points
    tree = STRtree(asset_points)

    def snap_pt(p: Point) -> Point:
        hits = tree.query(p.buffer(tol))
        best, best_d = None, float("inf")
        for h in hits:
            idx = _hit_to_index(h, asset_points)
            cand = asset_points[idx]
            d = p.distance(cand)
            if d < best_d:
                best_d = d
                best = cand
        return best if best is not None and best_d <= tol else p  # fallback to original if no match

    # Snap start and end point of each cable; preserve intermediate vertices
    out = []
    for c in cables:
        ls: LineString = c["geom"]
        coords = list(ls.coords)
        if len(coords) < 2:
            out.append(c)
            continue
        a = snap_pt(Point(coords[0]))
        b = snap_pt(Point(coords[-1]))
        # Preserve intermediate vertices; only endpoints are snapped
        out.append({**c, "geom": LineString([a.coords[0], *coords[1:-1], b.coords[0]])})

    return out


def collect_asset_points(G, keys=("joints", "cabinets")):
    """
    Gather all asset Point geometries stored on graph nodes.

    Used to build the candidate list for cable-endpoint snapping — we need the
    exact Point objects that were attached to the graph so the snapped coordinates
    will match node positions precisely.
    """
    pts = []
    for _, d in G.nodes(data=True):
        for k in keys:
            for a in d.get(k, []):
                if "pt" in a:
                    pts.append(a["pt"])
    return pts
