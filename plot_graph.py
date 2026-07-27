from shapely.geometry import LineString


def split_edge_at_point(G, click_pt, tol=10.0):
    """
    Insert a new node into the graph by splitting the edge nearest to click_pt.

    Used when the user Shift+clicks on the map to place a proposed joint that
    doesn't coincide with an existing chamber — the click is projected onto the
    nearest duct edge and the edge is replaced with two shorter edges so the
    new node becomes a proper graph vertex that the router can use.

    Returns the new node ID, an existing endpoint ID if the projection lands
    within eps of an endpoint, or None if click_pt is farther than tol from
    every edge.
    """
    # Find the closest edge to the click point
    best, best_dist = None, float("inf")
    for u, v, data in G.edges(data=True):
        seg = LineString([(G.nodes[u]["x"], G.nodes[u]["y"]), (G.nodes[v]["x"], G.nodes[v]["y"])])
        d = seg.distance(click_pt)
        if d < best_dist:
            best_dist = d
            best = (u, v, data, seg)

    if best is None or best_dist > tol:
        return None  # click too far from any edge

    # Project the click onto that edge
    u, v, data, seg = best
    proj_dist = seg.project(click_pt)  # distance along segment to nearest point
    proj_pt = seg.interpolate(proj_dist)
    px, py = proj_pt.x, proj_pt.y

    # If the projection lands practically at an existing endpoint, reuse that
    # node rather than creating a micro-edge of near-zero length
    eps = 0.01
    if proj_dist <= eps:
        return u
    if proj_dist >= seg.length - eps:
        return v

    # Otherwise split the edge at the projected point and return the new node
    # Stable node ID: tuple so it won't collide with (x, y) chamber/junction nodes
    new_id = ("SPLIT", round(px, 3), round(py, 3))
    if new_id in G:
        return new_id  # already split here - return existing node

    G.remove_edge(u, v)
    G.add_node(new_id, x=px, y=py, kind=G.nodes[u].get("kind"))
    G.add_edge(u, new_id, **dict(data))  # copy all edge attributes to both halves
    G.add_edge(new_id, v, **dict(data))

    return new_id


def plot_paths(ax, G, paths, linewidth=1.2, color="0.6"):
    """
    Draw one or more node-path routes onto a matplotlib Axes.

    Kept separate from the main graph render so the GUI can redraw routes
    independently without rebuilding the base map layer.
    """
    pos = {n: (d["x"], d["y"]) for n, d in G.nodes(data=True)}
    for p in paths:
        if not p or len(p) < 2:
            continue
        for u, v in zip(p, p[1:]):
            x1, y1 = pos[u]
            x2, y2 = pos[v]
            ax.plot([x1, x2], [y1, y2], linewidth=linewidth, color=color)
