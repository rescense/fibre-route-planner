import networkx as nx
import re
from shapely.geometry import Point, LineString
from shapely.strtree import STRtree
import routing_configuration as cfg
from cable import _hit_to_index


def rag_from_layer(layer_name: str | None) -> str | None:
    """
    Extract RAG status from a duct layer name.

    Layer naming convention encodes wayleave/capacity risk as a trailing letter:
      Civils-PIA-Exist-Duct-G  -> GREEN  (clear, preferred)
      Civils-PIA-Exist-Duct-A  -> AMBER  (some risk, minor penalty)
      Civils-PIA-Exist-Duct-R  -> RED    (wayleave or capacity issue, heavy penalty)

    Returns None for layers that carry no RAG information (e.g. chambers).
    """
    if not layer_name:
        return None
    m = re.search(r"-Duct-([GAR])$", layer_name, re.IGNORECASE)
    if not m:
        return None
    return {"G": "GREEN", "A": "AMBER", "R": "RED"}[m.group(1).upper()]


def snap_point_to_targets(p, tree, targets, tol=cfg.SNAP_TOL):
    """
    Snap point p to the nearest target geometry within tol.

    Duct endpoints in DXF drawings are often drawn slightly off the chamber
    symbol they connect to.  Snapping before graph construction ensures duct
    edges share the same node as the chamber, keeping the graph connected.
    """
    if tree is None or not targets:
        return p

    hits = tree.query(p.buffer(tol))
    best_pt, best_d = None, float("inf")

    for h in hits:
        cand = targets[_hit_to_index(h, targets)]
        d = p.distance(cand)
        if d < best_d:
            best_pt, best_d = cand, d

    return best_pt if best_pt is not None and best_d <= tol else p


def build_graph(ducts, chambers):
    """
    Build a weighted NetworkX graph from duct polylines and chamber points.

    Each duct vertex becomes a node; consecutive vertices become edges weighted
    by physical length x RAG multiplier.  Snapping duct endpoints to chambers
    ensures that chambers act as proper network junctions rather than isolated
    points floating near (but not on) the duct topology.

    Where parallel edges exist (same node pair from overlapping duct drawings)
    only the lowest-cost edge is kept, matching real-world behaviour where the
    router would pick the better duct regardless of drawing order.
    """
    G = nx.Graph()

    # Build spatial index for chamber points
    ch_pts = list(chambers)
    chamber_tree = STRtree(ch_pts) if ch_pts else None

    def node_id(pt):
        # Quantise to SNAP_TOL grid so nearby points collapse to the same node
        qx = round(pt.x / cfg.SNAP_TOL) * cfg.SNAP_TOL
        qy = round(pt.y / cfg.SNAP_TOL) * cfg.SNAP_TOL
        return (qx, qy)

    # Add chamber nodes first so they carry kind="chamber" even if a duct
    # endpoint later lands on the same grid cell
    for c in chambers:
        nid = node_id(c)
        G.add_node(nid, x=nid[0], y=nid[1], kind="chamber")

    # Process each duct - read RAG status, snap endpoints to chambers, build edges
    for item in ducts:
        d = item["geom"]
        layer = item.get("layer")
        rag = rag_from_layer(layer)
        mult = cfg.RAG_MULTIPLIER.get(rag, cfg.DEFAULT_WEIGHT)

        coords = list(d.coords)
        points = [Point(x, y) for x, y in coords]

        # Only snap endpoints - interior vertices are duct geometry, not junctions
        if chamber_tree:
            points[0] = snap_point_to_targets(points[0], chamber_tree, ch_pts)
            points[-1] = snap_point_to_targets(points[-1], chamber_tree, ch_pts)

        # Build edges between consecutive vertices
        for p1, p2 in zip(points, points[1:]):
            n1 = node_id(p1)
            n2 = node_id(p2)
            if n1 == n2:
                continue  # zero-length segment after snapping, skip

            seg_len = LineString([p1, p2]).length
            seg_cost = seg_len * mult  # routing cost, not physical length

            # Preserve "chamber" kind if the node was already added above
            G.add_node(n1, x=n1[0], y=n1[1], kind=G.nodes.get(n1, {}).get("kind", "junction"))
            G.add_node(n2, x=n2[0], y=n2[1], kind=G.nodes.get(n2, {}).get("kind", "junction"))

            # Store both physical length and routing cost - also keep rag and layer for debugging
            if G.has_edge(n1, n2):
                existing_rag = G[n1][n2].get("rag")
                new_has_rag = rag is not None
                existing_has_rag = existing_rag is not None
                # Explicit RAG data always beats a plain (no-RAG) layer
                # When both are the same type (both RAG or both plain), keep the cheaper one
                if (new_has_rag and not existing_has_rag) or \
                   (new_has_rag == existing_has_rag and seg_cost < G[n1][n2].get("weight", float("inf"))):
                    G[n1][n2].update(weight=seg_cost, length=seg_len, rag=rag, layer=layer)
            else:
                G.add_edge(n1, n2, weight=seg_cost, length=seg_len, rag=rag, layer=layer)

    return G
