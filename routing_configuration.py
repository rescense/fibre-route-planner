# Multiplier applied to edge weights on spans with installed fibre.
# < 1 makes those spans cheaper to route through, encouraging splicing into
# existing cables rather than blowing new ones - without forcing it (not 0).
EXISTING_FIBRE_MULT = 0.3

# Tolerance used when snapping duct endpoints to chambers and assets to nodes.
# 0.5 m matches typical drawing precision for the source DXF files.
SNAP_TOL = 0.5

# Edge weight multipliers by RAG status.
# GREEN: no constraint - base physical length used as cost.
# AMBER: capacity risk - moderate penalty to prefer greener routes.
# RED:  full or almost full duct - heavy penalty, but not infinite so the
# router can still take a short red hop when it leads directly to a joint.
RAG_MULTIPLIER = {
    "GREEN": 1.0,
    "AMBER": 3.0,
    "RED": 10,
}

DEFAULT_WEIGHT = 1  # fallback for Civils-Exist-Trench, Civils-GIS-Exist, or any unrecognised layer if they don't have RAG status

# DXF layer names for each asset type.
# Kept here so swapping survey conventions only requires changes in one place.
OS_MAPPING_LAYER = "OS Mapping"  # base-map background rendered beneath the duct network

DUCT_LAYERS = {
    # RAG-rated layers - explicit condition data, take priority over plain layers
    "Civils-PIA-Exist-Duct-A",
    "Civils-PIA-Exist-Duct-G",
    "Civils-PIA-Exist-Duct-R",
    "Civils-Exist-Duct-R",
    "Civils-Exist-Duct-G",
    "Civils-Exist-Duct-A",
    # Plain duct layers - no RAG data, assigned DEFAULT_WEIGHT
    # Deduplicated against RAG layers in build_graph so they only appear where no RAG duct exists
    "Civils-Exist-Trench",
    "Civils-GIS-Exist",
    "Civils-PIA-Exist-Duct",
}
CHAMBER_LAYERS = {"Civils-Exist-Chamber", "Civils-PIA-Exist-Structure"}
CABLE_LAYERS = {"Cable-Fibre-GIS-Exist"}
JOINT_LAYERS = {"Cable-Fibre-DP-Exist"}
CABINET_LAYER = {"Civils-Exist-Cabinet"}

# Default attribute values written to joint INSERT blocks on export.
# These match the ATTDEF tags in the source DXF block definition.
JOINT_ATTR_DEFAULTS = {
    "LABEL":     "",
    "TYPE":      "JOINT",
    "SPLITTERS": "0",
    "CAPACITY":  "0",
}

JOINT_TYPE_OPTIONS = ["JOINT"]  # values shown in the TYPE dropdown for proposed joints

# Splitter configuration options shown in the joint attribute form.
# Each tuple is (splitters_label, capacity_value) - selecting a row populates both fields.
SPLITTER_CAPACITY_OPTIONS = [
    ("0",   "0"),
    ("3x4", "12"),
    ("6x4", "24"),
]

# Default attribute values for proposed cable entities.
CABLE_ATTR_DEFAULTS = {
    "LENGTH":     "",
    "ID":         "",
    "FIBRECOUNT": "",
    "CABLETYPE":  "",
    "DUCTTYPE":   "",
}

# Combined cable options: (fibrecount, cabletype, ducttype).
# Selecting one row in the GUI populates all three fields at once to reduce
# data-entry errors when specifying standard cable assemblies.
CABLE_OPTIONS = [
    ("12F",     "Blown",        "7/3.5"),
    ("12F",     "Blown",        "7/3.7"),
    ("12F",     "Blown O/H",    "7/3.7"),
    ("12F",     "Blown Buried", "2x8/4"),
    ("24F",     "Blown Dist",   "7/3.5"),
    ("24F",     "Blown",        "7/3.5"),
    ("24F",     "Blown Trunk",  "10/7 Single"),
    ("24F",     "Blown Buried", "12/8 Twin"),
    ("24F(24)", "Blown",        "8/5 Single"),
    ("48F",     "Blown",        "14/10 Single"),
    ("48F",     "Blown Buried", "16/10 Twin"),
    ("96F",     "Blown",        "14/10 Single"),
    ("96F",     "Blown Buried", "16/10 Twin"),
    ("144F",    "Blown",        "16/12 Single"),
    ("144F",    "Blown Buried", "16/12 Twin"),
    ("288F",    "Blown",        "18/14 Single"),
    ("288F",    "Blown Buried", "18/14 Twin"),
]

# DXF layer names for proposed (output) entities.
# Using palette-matched layer names means the overlay inherits the correct
# colours and visibility settings from the original drawing automatically.
PROPOSED_ROUTE_LAYER = "Cable-Fibre-Dist"
PROPOSED_JOINT_LAYER = "Cable-Fibre-DP"
JOINT_BLOCK_NAME = "Cable-Fibre-Joint"
