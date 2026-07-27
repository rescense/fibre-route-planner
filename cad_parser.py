import ezdxf
from shapely.geometry import LineString, Point


def open_modelspace(dxf_path):
    # Open a DXF file and return its modelspace
    doc = ezdxf.readfile(dxf_path)
    return doc.modelspace()


def polyline_to_linestring(e):
    # Convert an LWPOLYLINE or POLYLINE entity to a Shapely LineString
    t = e.dxftype()
    if t == "LWPOLYLINE":
        pts = [(p[0], p[1]) for p in e.get_points("xy")]
    elif t == "POLYLINE":
        pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
    else:
        return None
    if len(pts) < 2:
        return None
    return LineString(pts)


def extract_lines(msp, layers, dxftypes=("LWPOLYLINE",)):
    """
    Pull linear entities from the modelspace that match layer and type filters.

    Returns a list of dicts: {geom: LineString, layer: str, dxftype: str}.
    LINE entities are converted directly; LWPOLYLINE/POLYLINE via polyline_to_linestring.
    """
    out = []
    for e in msp:
        # Filter by layer and entity type before doing any geometry work
        if e.dxf.layer not in layers:
            continue
        if e.dxftype() not in dxftypes:
            continue
        if e.dxftype() == "LINE":
            geom = LineString([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)])
        else:
            geom = polyline_to_linestring(e)
        if geom:
            out.append({"geom": geom, "layer": e.dxf.layer, "dxftype": e.dxftype()})
    return out


def extract_inserts(msp, layers, block_names=None):
    """
    Pull block INSERT entities (joints, cabinets) from the modelspace.

    Block attributes are preserved so the router can read existing LABEL, TYPE,
    SPLITTERS, CAPACITY fields from the DXF without needing a separate database.

    Returns a list of dicts: {pt: Point, layer: str, block: str, attrs: dict}.
    """
    out = []
    for e in msp:
        if e.dxftype() != "INSERT":
            continue
        if e.dxf.layer not in layers:
            continue
        if block_names and e.dxf.name not in block_names:
            continue
        ip = e.dxf.insert
        # Extract block attributes (LABEL, TYPE, etc.) from the INSERT entity
        attrs = {a.dxf.tag: a.dxf.text for a in e.attribs}
        out.append({"pt": Point(ip.x, ip.y), "layer": e.dxf.layer, "block": e.dxf.name, "attrs": attrs})
    return out


def extract_points_like(msp, layers):
    """
    Extract point-like entities (CIRCLE, POINT, INSERT) as Shapely Points.

    Chambers appear as circles or inserts in different DXF exports; treating all
    three entity types uniformly avoids source-specific special-casing.

    Returns list[Point].
    """
    pts = []
    for e in msp:
        if e.dxf.layer not in layers:
            continue
        t = e.dxftype()
        if t == "CIRCLE":
            pts.append(Point(e.dxf.center.x, e.dxf.center.y))
        elif t == "POINT":
            p = e.dxf.location
            pts.append(Point(p.x, p.y))
        elif t == "INSERT":
            ip = e.dxf.insert
            pts.append(Point(ip.x, ip.y))
    return pts


def load_design_inputs(dxf_path, cfg):
    """
    Single entry point for loading all asset types from a DXF file.

    Keeps layer-name knowledge in routing_configuration so this function doesn't 
    need to care about the format — swapping DXF conventions only requires changing cfg.

    Returns (ducts, chambers, cables, joints, cabs, os_mapping).
    """
    msp = open_modelspace(dxf_path)
    # Extract each asset type from the modelspace using the layer names from cfg
    ducts      = extract_lines(msp, cfg.DUCT_LAYERS, dxftypes=("LWPOLYLINE",))
    chambers   = extract_points_like(msp, cfg.CHAMBER_LAYERS)
    cables     = extract_lines(msp, cfg.CABLE_LAYERS, dxftypes=("LINE", "LWPOLYLINE", "POLYLINE"))
    joints     = extract_inserts(msp, cfg.JOINT_LAYERS)
    cabs       = extract_inserts(msp, cfg.CABINET_LAYER)
    os_mapping = extract_lines(msp, {cfg.OS_MAPPING_LAYER}, dxftypes=("LINE", "LWPOLYLINE", "POLYLINE"))
    return ducts, chambers, cables, joints, cabs, os_mapping
