# Fibre Route Planner

Graph-based optimisation of fibre network routes from CAD (DXF) maps — built as part of
my final-year dissertation, *"Graph-Based Optimisation of Fibre Network Routes Using CAD
Maps."*

Given a CAD design (ducts, chambers, joints, cabinets, existing cables) exported as DXF,
the tool builds a weighted routing graph and finds the best fibre path between two
points, taking into account duct condition (RAG rating) and reuse of existing fibre.

## How it works

1. **Parse** — `cad_parser.py` reads the DXF modelspace with `ezdxf` and converts
   duct/chamber geometry into Shapely `LineString`/`Point` objects.
2. **Build graph** — `civils.py` and `cable.py` construct a `networkx` graph: duct
   polylines become weighted edges (RAG-rated condition affects cost), and
   joints/cabinets/existing cables are snapped onto the nearest graph nodes.
3. **Route** — `algorithms.py` runs Dijkstra for a single shortest path, or Yen's
   algorithm for up to *k* alternative routes, so you can compare options rather than
   just take the single cheapest path. Existing fibre spans get a cost discount to
   encourage reuse over new build.
4. **Review & export** — `gui.py` (PySide6) provides an interactive map to select
   start/end points, compare candidate routes, and inspect route cost/length.
   `export_dxf.py` writes the chosen route back out as a DXF layer.

## Requirements

```
pip install -r requirements.txt
```

Built and tested with Python 3.13.

## Usage

```
python main.py
```

This launches the PySide6 GUI. Load a DXF design, select source/destination points on
the map, and the tool will compute and display candidate fibre routes.

## Project structure

```
.
├── main.py                   # Entry point — launches the GUI
├── gui.py                    # PySide6 interactive map/GUI
├── cad_parser.py             # DXF parsing → Shapely geometry
├── civils.py                 # Duct/chamber topology → weighted graph
├── cable.py                  # Joint/cabinet/cable snapping, existing-fibre discount
├── algorithms.py             # Dijkstra + Yen's k-shortest-paths routing
├── pipeline.py                # Orchestrates parse → build graph → route
├── plot_graph.py              # Graph/route visualisation helpers
├── export_dxf.py              # Writes the chosen route back to DXF
├── routing_configuration.py   # Routing parameters/config
├── theme.py                   # GUI styling
└── icons/                     # App icons
```

## Notes

- Sample DXF input files are not included in this repo.
- A PyInstaller spec (`main.spec`) is included for building a standalone executable, but
  build output (`build/`, `dist/`) is not committed.
