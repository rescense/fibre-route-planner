import networkx as nx


def dijkstra_path(G, src_node, dst_node):
    """
    Single shortest path between two nodes using weighted Dijkstra.

    Uses the 'weight' edge attribute, which already incorporates RAG penalties
    and the existing-fibre discount - so the returned length reflects routing
    cost, not physical metres.

    Returns (path_nodes, cost).
    Raises nx.NetworkXNoPath if the graph is disconnected between src and dst.
    """
    # Run both calls together - path and cost use the same weight so results are consistent
    path_nodes = nx.shortest_path(G, src_node, dst_node, weight="weight", method="dijkstra")
    cost = nx.shortest_path_length(G, src_node, dst_node, weight="weight", method="dijkstra")
    return path_nodes, float(cost)


def k_shortest_paths(G, src_node, dst_node, k=5, weight="weight"):
    """
    Up to k loopless paths ordered by ascending total weight (Yen's algorithm).

    Returning multiple alternatives lets the user choose a route that trades
    off cost against other factors (e.g. shorter physical length, fewer red
    sections) that the weight alone doesn't capture.

    Returns a list of node lists; raises RuntimeError if no path exists at all.
    """
    paths = []
    try:
        gen = nx.shortest_simple_paths(G, src_node, dst_node, weight=weight)
        for _ in range(k):
            paths.append(next(gen))
    except (nx.NetworkXNoPath, StopIteration):
        # StopIteration: fewer than k paths exist - that's fine, return what we have
        # NetworkXNoPath: graph is disconnected, caught below
        pass
    if not paths:
        raise RuntimeError("No route found")
    return paths


def path_cost(G, path_nodes, key="weight"):
    """
    Sum an edge attribute along a node sequence.

    Used both for the routing cost ('weight') and for the real physical length
    ('length') so the UI can display metres independently of penalty-adjusted cost.

    Missing edge attributes default to 0.0.
    """
    return float(sum(G[u][v].get(key, 0.0) for u, v in zip(path_nodes, path_nodes[1:])))
