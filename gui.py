"""
gui.py – PySide6 front-end for the fibre routing tool.

Replaces tkinter file picker and matplotlib ginput interaction with a full
three-panel GUI.  Core logic files are not modified.
"""

# stdlib
import sys
import os

# PySide6
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QHBoxLayout, QVBoxLayout, QFormLayout,
    QLabel, QPushButton, QDoubleSpinBox, QLineEdit,
    QListWidget, QListWidgetItem, QCheckBox,
    QScrollArea, QFrame, QGroupBox, QTabWidget,
    QFileDialog, QInputDialog, QMessageBox, QSizePolicy, QSplitter,
    QComboBox,
)
from PySide6.QtCore import Qt, Signal, QThread, QSize
from PySide6.QtGui import QIcon

# matplotlib (must set backend before any other mpl import)
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.collections import LineCollection

# shapely
from shapely.geometry import Point

# project
import cad_parser
import pipeline
import plot_graph as pg
import algorithms
import export_dxf
import routing_configuration as cfg
import theme as th
from theme import build_qss

# constants
PICK_TOL           = 10.0   # metres - radius for picking an existing asset node
SNAP_TOL_EDGE      = 15.0   # metres - radius for splitting an edge to create new joint
NEW_JOINT_CHAMBER_TOL = 5.0  # metres - new joint must be placed within this distance of a chamber


# helpers

def _base_dir() -> str:
    # When frozen by PyInstaller, files are extracted to sys._MEIPASS
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

_ICONS_DIR = os.path.join(_base_dir(), "icons")

def _make_app_icon() -> QIcon:
    # Build a multi-resolution QIcon from the icons folder
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        path = os.path.join(_ICONS_DIR, f"icon{size}px.png")
        if os.path.exists(path):
            icon.addFile(path, QSize(size, size))
    return icon

# Node labels and types for display in the UI
def node_display_label(G, n) -> str:
    # First LABEL attr found on a joint or cabinet at node n, else str(n)
    d = G.nodes[n]
    for key in ("joints", "cabinets"):
        for asset in d.get(key, []):
            lbl = (asset.get("attrs") or {}).get("LABEL", "")
            if lbl:
                return lbl
    return str(n)

# Node type for display in the UI based on attached assets
def node_type_label(G, n) -> str:
    d = G.nodes[n]
    if d.get("cabinets"):
        return "Cabinet"
    if d.get("joints"):
        return "Joint"
    return "Node"


# background loader
class LoadWorker(QThread):
    """Parses DXF and builds the routing graph off the main thread."""
    finished = Signal(object, object)  # G, stats dict
    error    = Signal(str)

    def __init__(self, dxf_path: str, parent=None):
        super().__init__(parent)
        self.dxf_path = dxf_path

    def run(self):
        try:
            ducts, chambers, cables, joints, cabs, os_mapping = cad_parser.load_design_inputs(
                self.dxf_path, cfg
            )
            G = pipeline.build_routing_graph(ducts, chambers, cables, joints, cabs)
            G.graph["os_mapping"] = os_mapping
            stats = {
                "nodes":    G.number_of_nodes(),
                "edges":    G.number_of_edges(),
                "existing": sum(
                    1 for _, _, d in G.edges(data=True) if d.get("existing_fibre")
                ),
            }
            self.finished.emit(G, stats)
        except Exception as exc:
            self.error.emit(str(exc))


# map canvas with interactive picking and panning

class MapCanvas(QWidget):
    """
    Embeds a matplotlib figure.  Mouse clicks on the axes are translated into
    node picks and emitted as signals — no ginput() used.
    """
    src_picked = Signal(object)   # emits picked node id
    dst_picked = Signal(object)   # emits picked node id
    message    = Signal(str)      # short text for the status bar

    def __init__(self, parent=None):
        super().__init__(parent)

        self._theme = th.DARK  # must be set before Figure and _style_axes
        self.fig = Figure(facecolor=self._theme["canvas_bg"])
        self.ax  = self.fig.add_subplot(111)
        self._style_axes()

        self.canvas = FigureCanvasQTAgg(self.fig)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.canvas)

        self.canvas.mpl_connect("button_press_event",   self._on_press)
        self.canvas.mpl_connect("motion_notify_event",  self._on_motion)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("scroll_event",         self._on_scroll)

        # state
        self._G:          object = None
        self._paths:      list   = []
        self._active_idx: int    = 0
        self._src:        object = None
        self._dst:        object = None
        self._rag_vis:       dict = {"GREEN": True, "AMBER": True, "RED": True}
        self._pan_data:    object = None   # (x0_px, y0_px, xlim, ylim) while panning
        self._fit_to_graph: bool = False   # fit view to graph nodes on next redraw

    # public interface

    def load_graph(self, G):
        self._G = G
        self._paths.clear()
        self._src = self._dst = None
        self._fit_to_graph = True  # zoom to graph nodes on first draw
        self.redraw()

    def set_paths(self, paths, active_idx=-1):
        self._paths     = paths
        self._active_idx = active_idx
        self.redraw()

    def set_active_path(self, idx: int):
        self._active_idx = idx
        self.redraw()

    def set_rag_visibility(self, rag_vis: dict):
        self._rag_vis = rag_vis
        self.redraw()

    # drawing 

    def set_theme(self, t: dict):
        self._theme = t
        self.fig.set_facecolor(t["canvas_bg"])
        self.redraw()

    def _style_axes(self):
        # Apply theme colours and fixed display properties to the axes
        self.ax.set_facecolor(self._theme["canvas_bg"])
        self.ax.set_aspect("equal", adjustable="box")
        self.ax.axis("off")
        self.fig.tight_layout(pad=0.5)

    def _rag_color(self, rag) -> str:
        # Return the theme colour for a given RAG status
        return {
            "GREEN": self._theme["rag_green"],
            "AMBER": self._theme["rag_amber"],
            "RED":   self._theme["rag_red"],
        }.get(rag, self._theme["canvas_edge_none"])

    def redraw(self):
        """
        Redraw the entire map from the current graph state.

        Draw order is intentional - each layer paints over the previous:
          1. OS mapping (base-map background)
          2. Duct edges (RAG-coloured, thin) - base network
          3. Existing fibre edges (thicker, blue), overlaid on ducts
          4. k-shortest paths, then the selected route highlight
          5. Node markers (chambers, joints, cabinets, src/dst)

        The axes limits are preserved across redraws so pan/zoom is not lost.
        On initial graph load (_fit_to_graph=True) the view is fitted to the
        graph node extents, ignoring the potentially larger OS mapping extent.
        """
        # Save current limits so pan/zoom survives the ax.clear() below
        restore_view = not self._fit_to_graph
        if restore_view:
            saved_xlim = self.ax.get_xlim()
            saved_ylim = self.ax.get_ylim()

        self.ax.clear()
        self._style_axes()
        G = self._G
        if G is None:
            self.canvas.draw_idle()
            return

        pos = {n: (d["x"], d["y"]) for n, d in G.nodes(data=True)}

        t = self._theme  # shorthand

        # OS mapping - rendered first so everything else sits on top
        os_segs = [list(item["geom"].coords) for item in G.graph.get("os_mapping", [])]
        if os_segs:
            self.ax.add_collection(
                LineCollection(os_segs, linewidths=0.4, colors=t["canvas_os_mapping"])
            )

        # Duct edges (RAG-coloured)
        for u, v, ed in G.edges(data=True):
            rag = ed.get("rag")
            if not self._rag_vis.get(rag, True):
                continue
            x1, y1 = pos[u]
            x2, y2 = pos[v]
            self.ax.plot([x1, x2], [y1, y2], linewidth=0.6, color=self._rag_color(rag))

        # Existing fibre
        for u, v, ed in G.edges(data=True):
            if ed.get("existing_fibre"):
                x1, y1 = pos[u]
                x2, y2 = pos[v]
                self.ax.plot([x1, x2], [y1, y2], linewidth=1.5, color=t["canvas_existing"])

        # All candidate paths in route colour - no route is pre-highlighted
        if self._paths:
            pg.plot_paths(self.ax, G, self._paths, linewidth=1.0, color=t["canvas_route"])

        # Overlay the selected route in highlight colour only after the user has chosen one
        if self._paths and self._active_idx >= 0:
            ai = min(self._active_idx, len(self._paths) - 1)
            pg.plot_paths(self.ax, G, [self._paths[ai]], linewidth=2.5, color=t["canvas_route_hi"])

        # Chambers
        ch = [(pos[n][0], pos[n][1])
              for n, d in G.nodes(data=True) if d.get("kind") == "chamber"]
        if ch:
            xs, ys = zip(*ch)
            self.ax.scatter(xs, ys, s=30, c=t["canvas_chamber"], marker="s", zorder=2, linewidths=0)

        # Joints
        jn = [(pos[n][0], pos[n][1])
              for n, d in G.nodes(data=True) if d.get("joints")]
        if jn:
            xs, ys = zip(*jn)
            self.ax.scatter(xs, ys, s=40, c=t["canvas_joint"], marker="o", zorder=3,
                            linewidths=1, edgecolors="#ffffff")

        # Cabinets
        cb = [(pos[n][0], pos[n][1])
              for n, d in G.nodes(data=True) if d.get("cabinets")]
        if cb:
            xs, ys = zip(*cb)
            self.ax.scatter(xs, ys, s=60, c=t["canvas_cabinet"], marker="^", zorder=3, linewidths=0)

        # Src marker
        if self._src and self._src in G:
            x, y = pos[self._src]
            self.ax.scatter([x], [y], s=120, c=t["src_marker"], marker="o",
                            zorder=10, linewidths=1, edgecolors="#ffffff")

        # Dst marker
        if self._dst and self._dst in G:
            x, y = pos[self._dst]
            self.ax.scatter([x], [y], s=120, c=t["dst_marker"], marker="o",
                            zorder=10, linewidths=1, edgecolors="#ffffff")

        # Set view: fit to graph nodes on initial load, otherwise restore saved limits
        if self._fit_to_graph:
            if pos:
                xs = [p[0] for p in pos.values()]
                ys = [p[1] for p in pos.values()]
                mx = (max(xs) - min(xs)) * 0.05 or 100
                my = (max(ys) - min(ys)) * 0.05 or 100
                self.ax.set_xlim(min(xs) - mx, max(xs) + mx)
                self.ax.set_ylim(min(ys) - my, max(ys) + my)
            self._fit_to_graph = False
        elif restore_view:
            self.ax.set_xlim(saved_xlim)
            self.ax.set_ylim(saved_ylim)

        self.canvas.draw_idle()

    # navigation: scroll-to-zoom + right-drag-to-pan

    def _on_scroll(self, event):
        if event.inaxes != self.ax or event.xdata is None:
            return
        factor = 1.25 if event.step > 0 else 1 / 1.25
        x, y   = event.xdata, event.ydata
        self.ax.set_xlim([x + (xl - x) / factor for xl in self.ax.get_xlim()])
        self.ax.set_ylim([y + (yl - y) / factor for yl in self.ax.get_ylim()])
        self.canvas.draw_idle()

    def _on_press(self, event):
        if event.button in (2, 3) and event.inaxes == self.ax:
            # Start pan - right-click or middle-click (scroll wheel press)
            self._pan_data = (
                event.x, event.y,
                list(self.ax.get_xlim()),
                list(self.ax.get_ylim()),
            )
            return
        if event.button == 1:
            self._on_left_click(event)

    def _on_motion(self, event):
        if self._pan_data is None:
            return
        x0, y0, xlim, ylim = self._pan_data
        bbox    = self.ax.get_window_extent()
        # Convert pixel delta to data-space delta; negated so the map follows the drag
        dx      = -(event.x - x0) / bbox.width  * (xlim[1] - xlim[0])
        dy      = -(event.y - y0) / bbox.height * (ylim[1] - ylim[0])
        self.ax.set_xlim(xlim[0] + dx, xlim[1] + dx)
        self.ax.set_ylim(ylim[0] + dy, ylim[1] + dy)
        self.canvas.draw_idle()

    def _on_release(self, event):
        if event.button in (2, 3):
            self._pan_data = None

    def _on_left_click(self, event):
        if event.inaxes != self.ax:
            return
        if event.xdata is None or event.ydata is None:
            return
        if self._G is None:
            return
        if self._pan_data is not None:
            return

        cx, cy = event.xdata, event.ydata
        shift  = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)

        if shift:
            node = self._pick_dst(cx, cy)
            if node is not None:
                self._dst = node
                self.dst_picked.emit(node)
                self.redraw()
        else:
            node = self._pick_src(cx, cy)
            if node is not None:
                self._src = node
                self.src_picked.emit(node)
                self.redraw()

    def _pick_src(self, cx, cy):
        """
        Find the nearest cabinet or joint to the click point within PICK_TOL.

        Source allows both asset types; destination is joints-only because a
        cabinet is a route origin, not a valid splice/termination point mid-route.
        """
        best, best_d = None, float("inf")
        for n, d in self._G.nodes(data=True):
            if d.get("cabinets") or d.get("joints"):
                x, y = d.get("x", 0), d.get("y", 0)
                dist  = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
                if dist < best_d:
                    best, best_d = n, dist
        if best is not None and best_d <= PICK_TOL:
            self.message.emit(
                f"Source → {node_type_label(self._G, best)}: "
                f"{node_display_label(self._G, best)}"
            )
            return best
        self.message.emit(
            f"No cabinet/joint within {PICK_TOL:.0f} m — zoom in and try again"
        )
        return None

    def _pick_dst(self, cx, cy):
        # Prefer an existing joint
        best, best_d = None, float("inf")
        for n, d in self._G.nodes(data=True):
            if d.get("joints"):
                x, y = d.get("x", 0), d.get("y", 0)
                dist  = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
                if dist < best_d:
                    best, best_d = n, dist
        if best is not None and best_d <= PICK_TOL:
            self.message.emit(
                f"Destination → Joint: {node_display_label(self._G, best)}"
            )
            return best

        # Reject if the click is not within NEW_JOINT_CHAMBER_TOL of a chamber
        nearest_ch_d = float("inf")
        for n, d in self._G.nodes(data=True):
            if d.get("kind") == "chamber":
                dist = ((d["x"] - cx) ** 2 + (d["y"] - cy) ** 2) ** 0.5
                if dist < nearest_ch_d:
                    nearest_ch_d = dist
        if nearest_ch_d > NEW_JOINT_CHAMBER_TOL:
            self.message.emit(
                f"New joint must be within {NEW_JOINT_CHAMBER_TOL:.0f} m of a chamber — click closer to a chamber"
            )
            return None

        # Create a new joint by splitting the nearest edge
        new_nid = pg.split_edge_at_point(self._G, Point(cx, cy), tol=SNAP_TOL_EDGE)
        if new_nid is None:
            self.message.emit("No duct within range — zoom in and try again")
            return None

        # If the split edge carried existing fibre, clear it on both halves.
        # The physical cable passes through this point — it does not terminate
        # here, so the router must not treat these spans as reusable from the
        # new joint. Restore weight from base_weight to undo the reuse discount.
        for nbr in self._G.neighbors(new_nid):
            ed = self._G[new_nid][nbr]
            if ed.get("existing_fibre"):
                ed["existing_fibre"] = False
                ed["existing_fibre_count"] = 0
                if "base_weight" in ed:
                    ed["weight"] = ed["base_weight"]

        nx_ = self._G.nodes[new_nid]["x"]
        ny_ = self._G.nodes[new_nid]["y"]
        name, ok = QInputDialog.getText(
            self, "New Joint",
            f"Create joint at ({nx_:.1f}, {ny_:.1f})?\nEnter label:",
            text="J-NEW",
        )
        if not ok:
            return None

        label = name.strip() or "J-NEW"
        self._G.nodes[new_nid].setdefault("joints", []).append({
            "pt":    Point(nx_, ny_),
            "layer": "Cable-Fibre-DP",
            "block": "Cable-Fibre-Joint",
            "attrs": {"LABEL": label, "TYPE": "JOINT"},
            "proposed": True,
        })
        self.message.emit(f"New joint '{label}' created at ({nx_:.1f}, {ny_:.1f})")
        return new_nid


# per-segment attribute form

def _node_has_proposed_joint(G, n) -> bool:
    # Return True if node n has at least one joint marked proposed=True
    return any(j.get("proposed", False) for j in G.nodes[n].get("joints", []))


class SegmentForm(QWidget):
    # Attribute form for one new cable segment (joint-to-joint or cab-to-joint).

    def __init__(self, segment_nodes, G, parent=None):
        super().__init__(parent)
        self._nodes    = segment_nodes
        self._duct_len = 0.0

        start_n     = segment_nodes[0]
        end_n       = segment_nodes[-1]
        start_label = node_display_label(G, start_n)
        end_label   = node_display_label(G, end_n)
        start_type  = node_type_label(G, start_n)
        end_type    = node_type_label(G, end_n)

        # Only show joint form if at least one endpoint has a proposed joint
        self._has_joint_form = (
            _node_has_proposed_joint(G, start_n) or
            _node_has_proposed_joint(G, end_n)
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(8)

        # Cable-Fibre block fields
        cable_group = QGroupBox("Cable-Fibre")
        cable_form  = QFormLayout(cable_group)
        cable_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        cable_form.setLabelAlignment(Qt.AlignRight)
        cable_form.setSpacing(4)
        cable_form.setContentsMargins(6, 6, 6, 6)

        # Combined cable selector - one pick populates all three fields
        self._cable_combo = QComboBox()
        self._cable_combo.addItem("— select —", None)
        for row in cfg.CABLE_OPTIONS:
            fc, ct, dt = row
            self._cable_combo.addItem(f"{fc}  —  {ct}  —  {dt}", row)
        cable_form.addRow("Cable type:", self._cable_combo)

        self._id_field        = QLineEdit()
        self._fibrecount_field = QLineEdit()
        self._cabletype_field  = QLineEdit()
        self._ducttype_field   = QLineEdit()
        cable_form.addRow("ID:",         self._id_field)
        # The rest of the fields are read-only and auto-filled based on the cable combo selection
        self._fibrecount_field.setReadOnly(True)
        self._cabletype_field.setReadOnly(True)
        self._ducttype_field.setReadOnly(True)

        cable_form.addRow("FIBRECOUNT:", self._fibrecount_field)
        cable_form.addRow("CABLETYPE:",  self._cabletype_field)
        cable_form.addRow("DUCTTYPE:",   self._ducttype_field)

        self._cable_combo.currentIndexChanged.connect(self._on_cable_selected)
        outer.addWidget(cable_group)

        # Cable-Fibre-Joint block fields (proposed joints only)
        if self._has_joint_form:
            joint_group = QGroupBox("Cable-Fibre-Joint")
            joint_form  = QFormLayout(joint_group)
            joint_form.setLabelAlignment(Qt.AlignRight)
            joint_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            joint_form.setSpacing(4)
            joint_form.setContentsMargins(6, 6, 6, 6)

            # Read the label set at creation time (via QInputDialog in _pick_dst)
            proposed_label = ""
            for n in (segment_nodes[0], segment_nodes[-1]):
                for j in G.nodes[n].get("joints", []):
                    if j.get("proposed", False):
                        proposed_label = (j.get("attrs") or {}).get("LABEL", "")
                        break
                if proposed_label:
                    break

            # Display as read-only - the user already named it at creation time
            self._label_display = QLineEdit(proposed_label)
            self._label_display.setReadOnly(True)
            joint_form.addRow("Joint name:", self._label_display)

            # TYPE - dropdown from JOINT_TYPE_OPTIONS
            # Note: TYPE, SPLITTERS, CAPACITY are shown for reference but are not
            # currently wired to the DXF export - the export reads attrs directly
            # from the graph node as set at joint creation time.
            self._type_combo = QComboBox()
            self._type_combo.addItems(cfg.JOINT_TYPE_OPTIONS)
            self._type_combo.setEditable(True)
            joint_form.addRow("TYPE:", self._type_combo)

            # SPLITTERS dropdown - selecting a row auto-fills CAPACITY
            self._splitter_combo = QComboBox()
            for splitters, capacity in cfg.SPLITTER_CAPACITY_OPTIONS:
                self._splitter_combo.addItem(splitters, (splitters, capacity))
            joint_form.addRow("SPLITTERS:", self._splitter_combo)

            # CAPACITY read-only - driven by SPLITTERS selection, not user-editable
            self._capacity_field = QLineEdit()
            self._capacity_field.setReadOnly(True)
            self._capacity_field.setText(cfg.SPLITTER_CAPACITY_OPTIONS[0][1])
            joint_form.addRow("CAPACITY:", self._capacity_field)

            self._splitter_combo.currentIndexChanged.connect(self._on_splitter_selected)
            outer.addWidget(joint_group)

        # Coil allowances
        coil_group = QGroupBox("Coil Allowances")
        coil_form  = QFormLayout(coil_group)
        coil_form.setLabelAlignment(Qt.AlignRight)
        coil_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        coil_form.setSpacing(4)
        coil_form.setContentsMargins(6, 6, 6, 6)

        self.spin_start = QDoubleSpinBox()
        self.spin_start.setRange(0, 9999)
        self.spin_start.setSuffix(" m")
        self.spin_start.setValue(10.0)
        coil_form.addRow(f"Start ({start_type}: {start_label}):", self.spin_start)

        self.spin_end = QDoubleSpinBox()
        self.spin_end.setRange(0, 9999)
        self.spin_end.setSuffix(" m")
        self.spin_end.setValue(10.0)
        coil_form.addRow(f"End ({end_type}: {end_label}):", self.spin_end)

        self.spin_start.valueChanged.connect(self._update_length)
        self.spin_end.valueChanged.connect(self._update_length)
        outer.addWidget(coil_group)

        # Computed cable length
        len_frame = QFrame()
        len_lay   = QHBoxLayout(len_frame)
        len_lay.setContentsMargins(4, 0, 4, 0)
        lbl_title = QLabel("Cable LENGTH:")
        lbl_title.setStyleSheet("font-weight: bold;")
        self.lbl_length = QLabel("—")
        self.lbl_length.setStyleSheet("font-weight: bold; color: #00e688; font-size: 14px;")
        len_lay.addWidget(lbl_title)
        len_lay.addWidget(self.lbl_length)
        len_lay.addStretch()
        outer.addWidget(len_frame)

        outer.addStretch()

    # cable combo slot

    def _on_cable_selected(self, idx: int):
        row = self._cable_combo.itemData(idx)
        if row is None:
            return
        fc, ct, dt = row
        self._fibrecount_field.setText(fc)
        self._cabletype_field.setText(ct)
        self._ducttype_field.setText(dt)

    def _on_splitter_selected(self, idx: int):
        data = self._splitter_combo.itemData(idx)
        if data is None:
            return
        _, capacity = data
        self._capacity_field.setText(capacity)

    # length

    def set_duct_length(self, metres: float):
        self._duct_len = metres
        self._update_length()

    def _update_length(self):
        total = self._duct_len + self.spin_start.value() + self.spin_end.value()
        self.lbl_length.setText(f"{total:.0f} m")

    # data extraction

    def get_cable_attrs(self) -> dict:
        total = self._duct_len + self.spin_start.value() + self.spin_end.value()
        return {
            "ID":         self._id_field.text().strip(),
            "FIBRECOUNT": self._fibrecount_field.text().strip(),
            "CABLETYPE":  self._cabletype_field.text().strip(),
            "DUCTTYPE":   self._ducttype_field.text().strip(),
            "LENGTH":     f"{total:.0f}",
        }

    def proposed_joint_label(self) -> str:
        # Returns the LABEL value if the joint form is shown, else ''
        if not self._has_joint_form:
            return ""
        return self._label_display.text().strip()


# attribute panel (right sidebar)

class AttributePanel(QWidget):
    # Right panel: per-segment attribute tabs and export button.

    export_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AttrPanel")
        self.setMinimumWidth(380)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 10, 8, 10)
        outer.setSpacing(8)

        hdr = QLabel("Cable Attributes")
        hdr.setStyleSheet("font-weight: bold; font-size: 13px; color: #bbb;")
        outer.addWidget(hdr)

        self.tabs = QTabWidget()
        self.tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        outer.addWidget(self.tabs, stretch=1)

        self.btn_export = QPushButton("Export DXF")
        self.btn_export.setObjectName("accent")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.export_requested)
        outer.addWidget(self.btn_export)

        self._forms: list = []
        self._show_placeholder()

    def _show_placeholder(self):
        self.tabs.clear()
        self._forms.clear()
        ph = QWidget()
        lay = QVBoxLayout(ph)
        lay.addStretch()
        lbl = QLabel(
            "Load a DXF, pick a source\nand destination, then run\nrouting to see attributes."
        )
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("color: #555; font-style: italic;")
        lay.addWidget(lbl)
        lay.addStretch()
        self.tabs.addTab(ph, "—")
        self.btn_export.setEnabled(False)

    def populate(self, new_segments, G):
        # Rebuild tabs - one per new cable segment
        self.tabs.clear()
        self._forms.clear()

        if not new_segments:
            self._show_placeholder()
            return

        for i, seg_nodes in enumerate(new_segments, 1):
            start  = node_display_label(G, seg_nodes[0])
            end    = node_display_label(G, seg_nodes[-1])

            form   = SegmentForm(seg_nodes, G, parent=self)
            form.setMinimumWidth(340)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(form)
            self.tabs.addTab(scroll, f"Seg {i}: {start} → {end}")
            self._forms.append(form)

        self.btn_export.setEnabled(True)

    def set_duct_lengths(self, lengths: list):
        for form, length in zip(self._forms, lengths):
            form.set_duct_length(length)

    def get_segments_nodes(self) -> list:
        return [f._nodes for f in self._forms]

    def get_segments_attrs(self) -> list:
        return [f.get_cable_attrs() for f in self._forms]


# sidebar (left panel)

class SidebarWidget(QWidget):
    """Left panel: load, route endpoint display, k-paths, RAG toggles, route list."""

    load_requested = Signal()
    run_requested  = Signal()
    rag_changed    = Signal(dict)   # {"GREEN": bool, "AMBER": bool, "RED": bool}
    route_selected = Signal(int)    # index into paths

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setMinimumWidth(220)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(10)

        # Load
        self.btn_load = QPushButton("Load DXF…")
        lay.addWidget(self.btn_load)
        self.btn_load.clicked.connect(self.load_requested)

        # Endpoints
        ep_group = QGroupBox("Route Endpoints")
        ep_form  = QFormLayout(ep_group)
        ep_form.setSpacing(5)
        self.lbl_src = QLabel("—")
        self.lbl_dst = QLabel("—")
        self.lbl_src.setWordWrap(True)
        self.lbl_dst.setWordWrap(True)
        ep_form.addRow("Source:", self.lbl_src)
        ep_form.addRow("Dest:", self.lbl_dst)
        lay.addWidget(ep_group)

        hint = QLabel("Click = source     Shift+Click = destination")
        hint.setStyleSheet("color: #555; font-size: 10px;")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        # Alternatives dropdown
        lay.addWidget(QLabel("Alternatives:"))
        self.combo_k = QComboBox()
        for label, k in (
            ("Recommended route only", 1),
            ("3 alternatives",         3),
            ("5 alternatives",         5),
            ("10 alternatives",        10),
        ):
            self.combo_k.addItem(label, k)
        self.combo_k.setCurrentIndex(2)  # default: 5 alternatives
        lay.addWidget(self.combo_k)

        # RAG visibility
        rag_group = QGroupBox("RAG Visibility")
        rag_lay   = QVBoxLayout(rag_group)
        rag_lay.setSpacing(4)
        self.chk_green = QCheckBox("Green")
        self.chk_amber = QCheckBox("Amber")
        self.chk_red   = QCheckBox("Red")
        for chk in (self.chk_green, self.chk_amber, self.chk_red):
            chk.setChecked(True)
            chk.stateChanged.connect(self._emit_rag)
            rag_lay.addWidget(chk)
        lay.addWidget(rag_group)

        # Run
        self.btn_run = QPushButton("Run Routing")
        self.btn_run.setObjectName("accent")
        self.btn_run.setEnabled(False)
        self.btn_run.clicked.connect(self.run_requested)
        lay.addWidget(self.btn_run)

        # Route results
        lay.addWidget(QLabel("Routes:"))
        self.route_list = QListWidget()
        self.route_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.route_list.currentRowChanged.connect(self.route_selected)
        lay.addWidget(self.route_list, stretch=1)

    # public interface

    def update_src(self, label: str):
        self.lbl_src.setText(label)

    def update_dst(self, label: str):
        self.lbl_dst.setText(label)

    def set_run_enabled(self, enabled: bool):
        self.btn_run.setEnabled(enabled)

    def update_routes(self, summary: list):
        self.route_list.clear()
        for i, s in enumerate(summary):
            item = QListWidgetItem(
                f"Route {i + 1}   {s['length_m']:.0f} m   (risk score {s['cost']:.0f})"
            )
            self.route_list.addItem(item)

    def _emit_rag(self):
        self.rag_changed.emit({
            "GREEN": self.chk_green.isChecked(),
            "AMBER": self.chk_amber.isChecked(),
            "RED":   self.chk_red.isChecked(),
        })


# main window

class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Fibre Route Planner")
        self.setWindowIcon(_make_app_icon())
        self.resize(1450, 900)

        # state
        self._dxf_path:    str    = ""
        self._G:           object = None
        self._paths:       list   = []
        self._best:        list   = []
        self._new_segs:    list   = []
        self._src:         object = None
        self._dst:         object = None
        self._load_worker          = None
        self._theme                = th.DARK

        # widgets
        self.sidebar    = SidebarWidget()
        self.map_canvas = MapCanvas()
        self.attr_panel = AttributePanel()

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.map_canvas)
        splitter.addWidget(self.attr_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([240, 900, 310])
        self.setCentralWidget(splitter)

        # theme toolbar
        toolbar = self.addToolBar("View")
        toolbar.setMovable(False)
        self._btn_theme = QPushButton("☀")
        self._btn_theme.setFixedWidth(36)
        self._btn_theme.clicked.connect(self._toggle_theme)
        toolbar.addWidget(self._btn_theme)

        # status bar 
        sb = self.statusBar()
        self._stat_nodes    = QLabel("Nodes: —")
        self._stat_edges    = QLabel("Edges: —")
        self._stat_existing = QLabel("Existing fibre edges: —")
        self._stat_segs     = QLabel("New segments: —")
        self._stat_length   = QLabel("Best route: —")
        for lbl in (self._stat_nodes, self._stat_edges,
                    self._stat_existing, self._stat_segs, self._stat_length):
            lbl.setObjectName("statLabel")
            sb.addPermanentWidget(lbl)

        # signals
        self.sidebar.load_requested.connect(self._on_load)
        self.sidebar.run_requested.connect(self._on_run)
        self.sidebar.rag_changed.connect(self.map_canvas.set_rag_visibility)
        self.sidebar.route_selected.connect(self._on_route_selected)

        self.map_canvas.src_picked.connect(self._on_src_picked)
        self.map_canvas.dst_picked.connect(self._on_dst_picked)
        self.map_canvas.message.connect(self.statusBar().showMessage)

        self.attr_panel.export_requested.connect(self._on_export)

    # theme toggle

    def _toggle_theme(self):
        if self._theme is th.DARK:
            self._theme = th.LIGHT
            self._btn_theme.setText("☽")  # moon = now in light mode, click for dark
        else:
            self._theme = th.DARK
            self._btn_theme.setText("☀")  # sun = now in dark mode, click for light
        QApplication.instance().setStyleSheet(build_qss(self._theme))
        self.map_canvas.set_theme(self._theme)

    # load

    def _on_load(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select DXF file", "", "DXF files (*.dxf);;All files (*.*)"
        )
        if not path:
            return
        self._dxf_path = path
        self.statusBar().showMessage(f"Loading {path} …")
        self.sidebar.btn_load.setEnabled(False)

        self._load_worker = LoadWorker(path, parent=self)
        self._load_worker.finished.connect(self._on_loaded)
        self._load_worker.error.connect(self._on_load_error)
        self._load_worker.start()

    def _on_loaded(self, G, stats: dict):
        self._G   = G
        self._src = self._dst = None
        self._paths.clear()
        self._new_segs.clear()

        self.map_canvas.load_graph(G)
        self.sidebar.btn_load.setEnabled(True)
        self.sidebar.set_run_enabled(False)
        self.sidebar.update_src("—")
        self.sidebar.update_dst("—")
        self.sidebar.route_list.clear()
        self.attr_panel._show_placeholder()

        self._stat_nodes.setText(f"Nodes: {stats['nodes']}")
        self._stat_edges.setText(f"Edges: {stats['edges']}")
        self._stat_existing.setText(f"Existing fibre: {stats['existing']} edges")
        self._stat_segs.setText("New segments: —")
        self._stat_length.setText("Best route: —")
        self.statusBar().showMessage(
            "DXF loaded — click to pick source, Shift+click to pick destination", 6000
        )

    def _on_load_error(self, msg: str):
        self.sidebar.btn_load.setEnabled(True)
        self.statusBar().showMessage(f"Error loading DXF: {msg}")

    # picks

    def _on_src_picked(self, n):
        self._src = n
        self.sidebar.update_src(
            f"{node_type_label(self._G, n)}: {node_display_label(self._G, n)}"
        )
        self._check_run_ready()

    def _on_dst_picked(self, n):
        self._dst = n
        self.sidebar.update_dst(
            f"{node_type_label(self._G, n)}: {node_display_label(self._G, n)}"
        )
        self._check_run_ready()

    def _check_run_ready(self):
        ready = (
            self._G is not None
            and self._src is not None
            and self._dst is not None
            and self._src != self._dst
        )
        self.sidebar.set_run_enabled(ready)

    # routing

    def _on_run(self):
        if not (self._G and self._src and self._dst):
            return
        try:
            # Compute routes and identify which ducts need new cable
            k = self.sidebar.combo_k.currentData()
            self._paths, self._best = pipeline.plan(
                self._G, self._src, self._dst, k=k
            )
            summary = pipeline.summarise_paths(self._G, self._paths)

            self._new_segs = pipeline.identify_new_cable_segments(self._G, self._best)
            duct_lengths   = [
                algorithms.path_cost(self._G, seg, "length")
                for seg in self._new_segs
            ]

            # Update UI - pre-select route 1 (lowest cost) as the default highlight
            self.sidebar.update_routes(summary)
            self.map_canvas.set_paths(self._paths, active_idx=0)
            self.sidebar.route_list.blockSignals(True)
            self.sidebar.route_list.setCurrentRow(0)
            self.sidebar.route_list.blockSignals(False)
            self.attr_panel.populate(self._new_segs, self._G)
            self.attr_panel.set_duct_lengths(duct_lengths)

            # Update status bar with segment count and best route length
            best_len = algorithms.path_cost(self._G, self._best, "length")
            self._stat_segs.setText(f"New segments: {len(self._new_segs)}")
            self._stat_length.setText(f"Best route: {best_len:.0f} m")

        except RuntimeError as exc:
            self.statusBar().showMessage(f"Routing error: {exc}")

    def _on_route_selected(self, idx: int):
        if 0 <= idx < len(self._paths):
            self.map_canvas.set_active_path(idx)

    # export

    def _on_export(self):
        if not self._dxf_path or not self._new_segs:
            return

        # Validate - every segment with a proposed joint must have a non-empty LABEL
        forms = self.attr_panel._forms
        missing = []
        for i, form in enumerate(forms, 1):
            if form._has_joint_form and not form.proposed_joint_label():
                tab_title = self.attr_panel.tabs.tabText(i - 1)
                missing.append(f"  Segment {i} ({tab_title})")

        if missing:
            QMessageBox.warning(
                self,
                "Missing Joint Label",
                "The following segments have a proposed joint with no name.\n"
                "Please enter a joint name before exporting:\n\n"
                + "\n".join(missing),
            )
            return

        # Ask the user where to save the output DXF
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Save overlay DXF", "proposed_overlay.dxf",
            "DXF files (*.dxf);;All files (*.*)"
        )
        if not out_path:
            return

        # Collect segment nodes and attributes from the attribute panel forms
        seg_nodes_list = self.attr_panel.get_segments_nodes()
        seg_attrs_list = self.attr_panel.get_segments_attrs()

        try:
            export_dxf.export_overlay_segments_dxf(
                original_dxf_path=self._dxf_path,
                G=self._G,
                segments=list(zip(seg_nodes_list, seg_attrs_list)),
                out_path=out_path,
                route_layer=cfg.PROPOSED_ROUTE_LAYER,
                joint_layer=cfg.PROPOSED_JOINT_LAYER,
                joint_block_name=cfg.JOINT_BLOCK_NAME,
            )
            self.statusBar().showMessage(f"Exported: {out_path}", 6000)
        except Exception as exc:
            self.statusBar().showMessage(f"Export error: {exc}")


# entry point

def run():
    app = QApplication(sys.argv)
    app.setStyleSheet(build_qss(th.DARK))
    app.setWindowIcon(_make_app_icon())
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    run()
