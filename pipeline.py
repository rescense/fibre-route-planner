import civils, cable, algorithms


def build_routing_graph(ducts, chambers, cables, joints, cabs, snap_tol=2.0, reuse_mult=0.3):
    """
    Construct the weighted routing graph from all DXF design inputs.

    Step order matters:
      1. Build the civils topology (duct edges weighted by RAG).
      2. Attach joints and cabinets to their nearest nodes so the router
         knows where valid cable termination points are.
      3. Snap existing cable endpoints to those same assets so the
         topological fibre inference connects to the right nodes.
      4. Mark edges with existing fibre and apply the reuse discount so
         the router prefers spans that already have an installed cable to
         splice into.
    """
    # Build civils topology from duct polylines and chamber points
    G = civils.build_graph(ducts, chambers)

    # Attach joints and cabinets to nearest nodes
    G = cable.attach_point_assets_to_nodes(G, joints, tol=snap_tol, key="joints")
    G = cable.attach_point_assets_to_nodes(G, cabs, tol=snap_tol, key="cabinets")

    # Snap existing cable endpoints to those same assets
    asset_pts = cable.collect_asset_points(G, keys=("joints", "cabinets"))
    cables_snapped = cable.cable_endpoints_to_nearest_assets(cables, asset_pts, tol=snap_tol)

    # Mark edges with existing fibre and apply reuse discount
    cable.mark_existing_fibre_topological(G, cables_snapped, snap_tol_node=snap_tol, weight_key="length")
    G = cable.apply_existing_fibre_discount(G, mult=reuse_mult)

    return G


def compute_routes(G, src, dst, k=5):
    """
    Return up to k alternative paths between src and dst ordered by routing cost.

    Raises RuntimeError if the graph is disconnected between the two nodes,
    which surfaces to the GUI as a user-visible error message.
    """
    paths = algorithms.k_shortest_paths(G, src, dst, k=k, weight="weight")
    if not paths:
        raise RuntimeError("No route found")
    return paths


def summarise_paths(G, paths):
    """
    Compute cost and physical length for each path.

    Keeping these separate in the summary lets the UI show both the
    penalty-adjusted risk score and the real metres to the user.

    Returns list of dicts: [{path, cost, length_m}, ...].
    """
    return [
        {
            "path": p,
            "cost": algorithms.path_cost(G, p, "weight"),
            "length_m": algorithms.path_cost(G, p, "length"),
        }
        for p in paths
    ]


def first_path(paths):
    # Return the first (lowest-cost) path, or None if the list is empty
    return paths[0] if paths else None


def plan(G, src, dst, k=5):
    """
    Run the full routing pipeline.

    Convenience wrapper used by the GUI after the user has picked src/dst.
    Returns (paths, best_path).
    """
    paths = compute_routes(G, src, dst, k=k)
    best = first_path(paths)
    return paths, best


def _has_asset(G, n):
    # Return True if node n has a joint or cabinet attached
    return bool(G.nodes[n].get("joints") or G.nodes[n].get("cabinets"))


def _snap_backward(path_nodes, G, idx):
    # Walk backwards from idx; return index of nearest joint/cabinet, or 0
    for i in range(idx, -1, -1):
        if _has_asset(G, path_nodes[i]):
            return i
    return 0  # no asset found - fall back to path start


def _snap_forward(path_nodes, G, idx):
    # Walk forward from idx; return index of nearest joint/cabinet, or last index
    for i in range(idx, len(path_nodes)):
        if _has_asset(G, path_nodes[i]):
            return i
    return len(path_nodes) - 1  # no asset found - fall back to path end


def identify_new_cable_segments(G, path_nodes):
    """
    Find the spans along path_nodes that need a new cable installed.

    A new cable is needed on any edge not already marked with existing_fibre.
    Raw runs of such edges may start or end at plain chamber nodes, but cables
    must terminate at joints or cabinets — so each run's endpoints are snapped
    outward to the nearest valid asset along the path.

    Adjacent runs that snap to the same asset pair are deduplicated so the
    exporter doesn't produce overlapping cable entities.

    Returns a list of node-lists, each representing one new cable segment
    from one joint/cabinet to another.
    """
    if len(path_nodes) < 2:
        return []

    # Collect indices of edges that don't already have fibre installed
    new_edge_idxs = [
        i for i, (u, v) in enumerate(zip(path_nodes, path_nodes[1:]))
        if not G.edges[u, v].get("existing_fibre", False)
    ]
    if not new_edge_idxs:
        return []  # entire route reuses existing fibre - no new cable needed

    # Group consecutive edge indices into contiguous runs.
    # end_ni is the index of the last NODE in the run (= last edge index + 1).
    runs = []
    run_start = new_edge_idxs[0]
    prev = new_edge_idxs[0]
    for idx in new_edge_idxs[1:]:
        if idx == prev + 1:
            prev = idx
        else:
            runs.append((run_start, prev + 1))
            run_start = prev = idx
    runs.append((run_start, prev + 1))

    # Snap each run's endpoints to the nearest joint/cabinet and deduplicate
    segments = []
    seen = set()
    for start_ni, end_ni in runs:
        s = _snap_backward(path_nodes, G, start_ni)
        e = _snap_forward(path_nodes, G, end_ni)
        if (s, e) not in seen:
            seen.add((s, e))
            segments.append(path_nodes[s: e + 1])

    return segments
