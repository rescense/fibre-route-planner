import ezdxf
from routing_configuration import (
    JOINT_ATTR_DEFAULTS,
    PROPOSED_ROUTE_LAYER,
    PROPOSED_JOINT_LAYER,
    JOINT_BLOCK_NAME,
)


def _normalise_attrs(attrs: dict) -> dict:
    """
    Raw attribute dicts can vary in structure, so we normalise them
    here against JOINT_ATTR_DEFAULTS to ensure consistency downstream.

    Ensures every INSERT written to DXF has all expected attribute tags,
    filling missing ones with their configured defaults.  This prevents
    ezdxf from raising on add_auto_attribs when a tag is absent.
    """
    src = {str(k).upper(): v for k, v in (attrs or {}).items()}
    return {
        tag: ("" if src.get(tag, default) is None else str(src.get(tag, default)))
        for tag, default in JOINT_ATTR_DEFAULTS.items()
    }


def set_block_attributes(ins, attrs: dict):
    # Normalise attrs and write them onto an INSERT entity in one step
    ins.add_auto_attribs(_normalise_attrs(attrs))


def export_overlay_segments_dxf(
    original_dxf_path: str,
    G,
    segments,
    out_path="proposed_overlay.dxf",
    route_layer=PROPOSED_ROUTE_LAYER,
    joint_layer=PROPOSED_JOINT_LAYER,
    joint_block_name=JOINT_BLOCK_NAME,
):
    """
    Overlay multiple new cable segments onto the original DXF in a single pass.

    Each segment gets its own LWPOLYLINE and cable label block so the CAD user
    sees distinct, individually-attributed cable entities rather than one merged
    polyline.  Proposed joints are written once after all segments to avoid
    duplicate INSERT entities when two adjacent segments share a joint endpoint.

    segments: list of (path_nodes, cable_attrs) — one entry per new cable segment.
    """
    # Open the original DXF so the overlay inherits all existing layers and blocks
    doc = ezdxf.readfile(original_dxf_path)
    msp = doc.modelspace()

    # Ensure the output layers exist before adding entities to them
    if route_layer not in doc.layers:
        doc.layers.new(route_layer)
    if joint_layer not in doc.layers:
        doc.layers.new(joint_layer)

    if joint_block_name not in doc.blocks:
        raise ValueError(f"Block '{joint_block_name}' not found in original DXF.")

    # Write one polyline + cable label block per segment
    for path_nodes, cable_attrs in segments:
        if not path_nodes or len(path_nodes) < 2:
            continue

        pts = [
            (float(G.nodes[n].get("x", n[0])), float(G.nodes[n].get("y", n[1])))
            for n in path_nodes
        ]

        polyline_entity = msp.add_lwpolyline(
            pts,
            dxfattribs={"layer": route_layer, "closed": False, "const_width": 0.6},
        )

        cable_entity = None
        if cable_attrs and "Cable-Fibre" in doc.blocks:
            mid_idx = len(pts) // 2  # place cable label at route midpoint
            mx, my = pts[mid_idx]
            cable_entity = msp.add_blockref(
                "Cable-Fibre",
                (mx, my),
                dxfattribs={"layer": route_layer},
            )
            cable_entity.add_auto_attribs({k: str(v) for k, v in cable_attrs.items()})

        if polyline_entity and cable_entity:
            # Group polyline + label so they move/delete together in CAD
            group = doc.groups.new(cable_attrs.get("ID", "CABLE-PROPOSED"))
            group.extend([polyline_entity, cable_entity])

    # Write proposed joints once (after all segments) to avoid duplicates at
    # shared endpoints where two adjacent cable segments meet
    for n, nd in G.nodes(data=True):
        for j in nd.get("joints", []):
            if not j.get("proposed", False):
                continue
            pt = j.get("pt")
            if pt is not None:
                xj, yj = float(pt.x), float(pt.y)
            else:
                xj = float(nd.get("x", n[0]))
                yj = float(nd.get("y", n[1]))
            ins = msp.add_blockref(joint_block_name, (xj, yj), dxfattribs={"layer": joint_layer})
            set_block_attributes(ins, j.get("attrs", {}) or {})

    doc.saveas(out_path)
    return out_path
