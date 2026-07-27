"""
theme.py — colour definitions for dark and light modes.

All QSS and matplotlib colour references in gui.py read from the active
theme dict.  No hex values are hardcoded elsewhere in the GUI.
"""

DARK = {
    # application chrome
    "bg":                "#1e1e1e",   # main window / widget background
    "surface":           "#252526",   # sidebar, panels, list backgrounds
    "border":            "#3c3c3c",   # borders, splitter handles
    "text_primary":      "#d4d4d4",
    "text_secondary":    "#999999",   # group box titles, hints

    # buttons
    "btn_bg":            "#3c3c3c",
    "btn_border":        "#555555",
    "btn_hover":         "#4e4e4e",
    "btn_pressed":       "#2a2a2a",
    "btn_disabled_bg":   "#2a2a2a",
    "btn_disabled_text": "#555555",

    # accent (blue) - used for accent buttons and focus rings
    "accent":            "#0e639c",
    "accent_hover":      "#1177bb",
    "accent_pressed":    "#0a4f7e",
    "accent_disabled":   "#1e3a52",

    # inputs, combos, spin boxes
    "input_bg":          "#3c3c3c",
    "input_border":      "#555555",
    "selection_bg":      "#094771",
    "spinner_btn":       "#4a4a4a",
    "combo_arrow":       "#aaaaaa",
    "combo_popup_bg":    "#2d2d2d",

    # list widget
    "list_bg":           "#252526",
    "list_hover":        "#2d2d2d",

    # tab bar
    "tab_bg":            "#2d2d2d",

    # scroll bar
    "scrollbar_bg":      "#1e1e1e",
    "scrollbar_handle":  "#555555",

    # status bar
    "status_bg":         "#007acc",
    "status_text":       "#e4e3e3",

    # matplotlib canvas
    "canvas_bg":         "#1e1e1e",
    "canvas_os_mapping": "#2e2e2e",   # OS base-map layer - muted so it sits behind the network
    "canvas_edge_none":  "#D8D8D8",   # duct edges with no RAG info - matches chamber colour
    "canvas_chamber":    "#D8D8D8",
    "canvas_joint":      "#0000FF",
    "canvas_cabinet":    "#ff0000",
    "canvas_existing":   "#0000FF",   # existing fibre edges
    "canvas_proposed":   "#00E5FF",   # proposed fibre overlay
    "canvas_route":      "#B388FF",   # unselected k-shortest routes (purple)
    "canvas_route_hi":   "#00E5FF",   # highlighted / selected route (cyan)
    "src_marker":        "#76FF03",
    "dst_marker":        "#FF9100",

    # RAG edge colours (duct network)
    "rag_green":         "#00ff00",
    "rag_amber":         "#ffbf00",
    "rag_red":           "#ff0000",
}

LIGHT = {
    # application chrome
    "bg":                "#f3f3f3",
    "surface":           "#ffffff",
    "border":            "#d0d0d0",
    "text_primary":      "#1e1e1e",
    "text_secondary":    "#777777",

    # buttons
    "btn_bg":            "#e8e8e8",
    "btn_border":        "#bbbbbb",
    "btn_hover":         "#d8d8d8",
    "btn_pressed":       "#c8c8c8",
    "btn_disabled_bg":   "#ebebeb",
    "btn_disabled_text": "#aaaaaa",

    # accent
    "accent":            "#0e639c",
    "accent_hover":      "#1177bb",
    "accent_pressed":    "#0a4f7e",
    "accent_disabled":   "#b0cce0",

    # inputs, combos, spin boxes
    "input_bg":          "#ffffff",
    "input_border":      "#bbbbbb",
    "selection_bg":      "#cce0f5",
    "spinner_btn":       "#d8d8d8",
    "combo_arrow":       "#555555",
    "combo_popup_bg":    "#ffffff",

    # list widget
    "list_bg":           "#ffffff",
    "list_hover":        "#e8e8e8",

    # tab bar
    "tab_bg":            "#e8e8e8",

    # scroll bar
    "scrollbar_bg":      "#f0f0f0",
    "scrollbar_handle":  "#bbbbbb",

    # status bar
    "status_bg":         "#007acc",
    "status_text":       "#2b2b2b",

    # matplotlib canvas
    "canvas_bg":         "#ffffff",
    "canvas_os_mapping": "#d0d0d0",   # OS base-map layer - light grey under the network
    "canvas_edge_none":  "#555555",   # matches chamber colour
    "canvas_chamber":    "#555555",
    "canvas_joint":      "#0044cc",
    "canvas_cabinet":    "#cc2200",
    "canvas_existing":   "#0044cc",
    "canvas_proposed":   "#0097A7",
    "canvas_route":      "#7B1FA2",   # purple
    "canvas_route_hi":   "#0097A7",   # teal/cyan
    "src_marker":        "#2E7D32",
    "dst_marker":        "#E65100",

    # RAG edge colours
    "rag_green":         "#2e7d32",
    "rag_amber":         "#f57f17",
    "rag_red":           "#c62828",
}

# Take one of the above dicts (light or dark) and generate a full QSS stylesheet string for the app.
def build_qss(t: dict) -> str:
    """Generate a full application QSS string from a theme dict."""
    return f"""
QMainWindow {{ background: {t['bg']}; }}

QWidget {{
    background: {t['bg']};
    color: {t['text_primary']};
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
}}

#Sidebar  {{ background: {t['surface']}; }}
#AttrPanel {{ background: {t['surface']}; }}

QGroupBox {{
    border: 1px solid {t['border']};
    border-radius: 4px;
    margin-top: 10px;
    padding: 8px 6px 6px 6px;
    font-weight: bold;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 8px;
    color: {t['text_secondary']};
}}

QPushButton {{
    background: {t['btn_bg']};
    border: 1px solid {t['btn_border']};
    border-radius: 3px;
    padding: 5px 12px;
    min-height: 26px;
}}
QPushButton:hover   {{ background: {t['btn_hover']}; }}
QPushButton:pressed {{ background: {t['btn_pressed']}; }}
QPushButton:disabled {{
    background: {t['btn_disabled_bg']};
    color: {t['btn_disabled_text']};
    border-color: {t['border']};
}}

QPushButton#accent {{
    background: {t['accent']};
    border-color: {t['accent_hover']};
    color: #ffffff;
    font-weight: bold;
}}
QPushButton#accent:hover    {{ background: {t['accent_hover']}; }}
QPushButton#accent:pressed  {{ background: {t['accent_pressed']}; }}
QPushButton#accent:disabled {{
    background: {t['accent_disabled']};
    color: #556677;
    border-color: {t['accent_disabled']};
}}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {t['input_bg']};
    border: 1px solid {t['input_border']};
    border-radius: 3px;
    padding: 3px 6px;
    selection-background-color: {t['selection_bg']};
}}
QLineEdit:read-only {{
    background: {t['btn_disabled_bg']};
    color: {t['text_secondary']};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: {t['accent']};
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background: {t['spinner_btn']}; border: none; width: 16px;
}}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {t['combo_arrow']};
    width: 0; height: 0; margin-right: 6px;
}}
QComboBox QAbstractItemView {{
    background: {t['combo_popup_bg']};
    border: 1px solid {t['input_border']};
    selection-background-color: {t['selection_bg']};
    color: {t['text_primary']};
}}

QListWidget {{
    background: {t['list_bg']};
    border: 1px solid {t['border']};
    border-radius: 3px;
    outline: none;
}}
QListWidget::item          {{ padding: 5px 8px; }}
QListWidget::item:hover    {{ background: {t['list_hover']}; }}
QListWidget::item:selected {{ background: {t['selection_bg']}; color: #ffffff; }}

QCheckBox::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {t['input_border']};
    border-radius: 2px;
    background: {t['input_bg']};
}}
QCheckBox::indicator:checked {{
    background: {t['accent']};
    border-color: {t['accent']};
}}

QTabWidget::pane {{ border: 1px solid {t['border']}; background: {t['surface']}; }}
QTabBar::tab {{
    background: {t['tab_bg']};
    padding: 5px 14px;
    border: 1px solid {t['border']};
    border-bottom: none;
}}
QTabBar::tab:selected {{
    background: {t['bg']};
    border-top: 2px solid {t['accent']};
    color: {t['text_primary']};
}}
QTabBar::tab:hover {{ background: {t['btn_hover']}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{
    background: {t['scrollbar_bg']}; width: 8px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {t['scrollbar_handle']}; border-radius: 4px; min-height: 20px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}

QSplitter::handle            {{ background: {t['border']}; }}
QSplitter::handle:horizontal {{ width: 2px; }}

QToolBar {{
    background: {t['surface']};
    border-bottom: 1px solid {t['border']};
    spacing: 4px;
    padding: 2px 6px;
}}

QStatusBar {{ background: {t['status_bg']}; color: {t['status_text']}; font-size: 11px; }}
QStatusBar::item {{ border: none; }}
QLabel#statLabel {{ color: {t['status_text']}; padding: 0 10px; border-right: 1px solid #0069b4; }}
"""
