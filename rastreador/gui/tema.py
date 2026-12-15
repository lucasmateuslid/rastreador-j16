"""Paletas claro/escuro (mesmas do mockup), QSS e ícones SVG desenhados na cor do tema."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PALETAS = {
    "light": dict(bg="#eef1f5", sf="#ffffff", sf2="#f5f7fa", bd="#d5dce5", bd2="#b9c3d0", tx="#111827", mu="#566478",
                  pr="#0a5ad4", prx="#ffffff", prb="#e3edff", ok="#0a7a4b", okb="#e1f5ea", wn="#9a5300", wnb="#fff0d6",
                  bad="#c0261b", badb="#fde6e3", inf="#0b6e8a", infb="#dff3f8", bar="#e3e8ef", code="#f3f5f8"),
    "dark": dict(bg="#0b111d", sf="#111a2b", sf2="#16213a", bd="#263249", bd2="#364866", tx="#e6edf7", mu="#97a5bb",
                 pr="#6aa6ff", prx="#06142e", prb="#142a52", ok="#4ade80", okb="#0f2a1c", wn="#fbbf24", wnb="#2d2106",
                 bad="#f87171", badb="#341313", inf="#5cc8e8", infb="#0f2a33", bar="#0e1626", code="#0b111d"),
}

# Ícones no estilo Lucide (24x24, traço). Mesmos caminhos do mockup.
IC = {
    "circle": "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18",
    "sun": "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8 M12 2v2 M12 20v2 M4.93 4.93l1.41 1.41 M17.66 17.66l1.41 1.41 M2 12h2 M20 12h2 M6.34 17.66l-1.41 1.41 M19.07 4.93l-1.41 1.41",
    "moon": "M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z",
    "eye": "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6",
    "eyeoff": "M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68 M6.61 6.61A13.53 13.53 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61 M2 2l20 20",
    "ok": "M22 11.08V12a10 10 0 1 1-5.93-9.14 M22 4L12 14.01l-3-3",
    "warn": "M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z M12 9v4 M12 17h.01",
    "bad": "M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20 M15 9l-6 6 M9 9l6 6",
    "info": "M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20 M12 16v-4 M12 8h.01",
    "plug": "M12 22v-5 M9 8V2 M15 8V2 M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z",
    "cpu": "M5 5h14v14H5z M9 9h6v6H9z M9 1v4 M15 1v4 M9 19v4 M15 19v4 M19 9h4 M19 14h4 M1 9h4 M1 14h4",
    "sim": "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M9 13h6v6H9z",
    "gps": "M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20 M12 2v4 M12 18v4 M2 12h4 M18 12h4",
    "server": "M2 4h20v6H2z M2 14h20v6H2z M6 7h.01 M6 17h.01",
    "flag": "M4 22V4 M4 4h13l-2 4 2 4H4",
    "lock": "M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4",
    "unlock": "M5 11h14v10H5z M8 11V7a4 4 0 0 1 7.5-2",
    "restart": "M3 12a9 9 0 1 0 3-6.7 M3 4v5h5",
    "download": "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4 M7 10l5 5 5-5 M12 15V3",
    "term": "M4 17l6-6-6-6 M12 19h8",
    "battery": "M15 7h1a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2h-2 M6 7H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h1 M11 7l-3 5h4l-3 5 M22 11v2",
    "signal": "M2 20h.01 M7 20v-4 M12 20v-8 M17 20V8 M22 4v16",
    "power": "M12 2v10 M18.4 6.6a9 9 0 1 1-12.77.04",
    "shield": "M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z",
    "refresh": "M3 12a9 9 0 0 1 15.5-6.3L21 8 M21 3v5h-5 M21 12a9 9 0 0 1-15.5 6.3L3 16 M3 21v-5h5",
    "save": "M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z M17 21v-8H7v8 M7 3v5h8",
    "trash": "M3 6h18 M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6 M10 11v6 M14 11v6 M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2",
    "list": "M8 6h13 M8 12h13 M8 18h13 M3 6h.01 M3 12h.01 M3 18h.01",
    "home": "M3 12l9-9 9 9 M5 10v10a1 1 0 0 0 1 1h3v-6h6v6h3a1 1 0 0 0 1-1V10",
    "sliders": "M4 21v-7 M4 10V3 M12 21v-9 M12 8V3 M20 21v-5 M20 12V3 M1 14h6 M9 8h6 M17 16h6",
    "bolt": "M13 2L3 14h9l-1 8 10-12h-9l1-8z",
    "clock": "M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20 M12 6v6l4 2",
    "layers": "M12 2L2 7l10 5 10-5-10-5z M2 17l10 5 10-5 M2 12l10 5 10-5",
}


def icone(nome: str, cor: str, tam: int = 18) -> QIcon:
    d = IC.get(nome, IC["info"])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{cor}" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round"><path d="{d}"/></svg>')
    pm = QPixmap(tam * 2, tam * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def cor(tema: str, nome: str) -> str:
    return PALETAS[tema][nome]


def fonte_mono(tam: int = 10) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setPointSize(tam)
    return f


def _arquivo_check(cor: str) -> str:
    import tempfile
    from pathlib import Path
    pasta = Path(tempfile.gettempdir()) / "rastreador-j16-ui"
    pasta.mkdir(exist_ok=True)
    f = pasta / f"check-{cor.lstrip('#')}.svg"
    if not f.exists():
        f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="{cor}" '
                     f'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
    return f.as_posix()


def _arquivo_seta(cor: str) -> str:
    import tempfile
    from pathlib import Path
    pasta = Path(tempfile.gettempdir()) / "rastreador-j16-ui"
    pasta.mkdir(exist_ok=True)
    f = pasta / f"seta-{cor.lstrip('#')}.svg"
    if not f.exists():
        f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M4 6l4 4 4-4" fill="none" stroke="{cor}" '
                     f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
    return f.as_posix()


def paleta_qt(tema: str):
    """Paleta do Qt com as cores do tema: o que o QSS não cobre (listas, popups, diálogos nativos) deixa de usar a do sistema."""
    from PySide6.QtGui import QPalette
    c = PALETAS[tema]; p = QPalette(); Q = QColor
    for papel, cor in ((QPalette.ColorRole.Window, c["bg"]), (QPalette.ColorRole.WindowText, c["tx"]), (QPalette.ColorRole.Base, c["sf"]),
                       (QPalette.ColorRole.AlternateBase, c["sf2"]), (QPalette.ColorRole.Text, c["tx"]), (QPalette.ColorRole.Button, c["sf"]),
                       (QPalette.ColorRole.ButtonText, c["tx"]), (QPalette.ColorRole.ToolTipBase, c["sf"]), (QPalette.ColorRole.ToolTipText, c["tx"]),
                       (QPalette.ColorRole.Highlight, c["pr"]), (QPalette.ColorRole.HighlightedText, c["prx"]), (QPalette.ColorRole.PlaceholderText, c["mu"]),
                       (QPalette.ColorRole.Link, c["pr"])):
        p.setColor(papel, Q(cor))
    for papel in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, papel, Q(c["mu"]))
    return p


def qss(tema: str) -> str:
    c = PALETAS[tema]
    chk = _arquivo_check(c["prx"]); seta = _arquivo_seta(c["mu"])
    return f"""
* {{ color:{c['tx']}; }}
QMainWindow, QDialog, QWidget#raiz {{ background:{c['bg']}; }}
QScrollArea, QScrollArea#painel {{ background:{c['bg']}; border:0; }}
QScrollArea#painel, QScrollArea#painel QWidget#raiz {{ background:{c['sf']}; border-left:0; }}
QScrollArea > QWidget > QWidget {{ background:{c['bg']}; }}
QWidget {{ font-size:13px; }}
QMenuBar {{ background:{c['bar']}; border-bottom:1px solid {c['bd']}; }}
QMenuBar::item {{ padding:4px 10px; background:transparent; }}
QMenuBar::item:selected {{ background:{c['prb']}; }}
QMenu {{ background:{c['sf']}; border:1px solid {c['bd2']}; padding:4px; }}
QMenu::item {{ padding:5px 22px; }} QMenu::item:selected {{ background:{c['prb']}; }}
QToolBar {{ background:{c['sf']}; border:0; border-bottom:1px solid {c['bd']}; padding:4px 8px; spacing:6px; }}
QToolButton {{ border:1px solid {c['bd2']}; border-radius:6px; padding:5px 12px; background:{c['sf']}; }}
QToolButton:hover {{ background:{c['prb']}; border-color:{c['pr']}; }} QToolButton:pressed {{ background:{c['bd']}; }}
QToolButton:checked {{ background:{c['prb']}; border-color:{c['pr']}; color:{c['pr']}; }}
QToolButton:disabled {{ color:{c['mu']}; border-color:{c['bd']}; background:transparent; }}
QToolButton[primario="true"] {{ background:{c['pr']}; color:{c['prx']}; border-color:{c['pr']}; font-weight:600; }}
QToolButton[primario="true"]:hover {{ background:{c['pr']}; border-color:{c['tx']}; }}
QToolButton[primario="true"]:disabled {{ background:{c['sf2']}; color:{c['mu']}; border-color:{c['bd']}; }}
QStatusBar {{ background:{c['bar']}; border-top:1px solid {c['bd']}; padding:2px 6px; }} QStatusBar QLabel {{ color:{c['mu']}; }}
QFrame#faixa {{ background:{c['sf']}; border-bottom:1px solid {c['bd']}; }}
QFrame#kpi {{ border-right:1px solid {c['bd']}; }}
QFrame#painel {{ background:{c['sf']}; border:0; }}
QFrame#cartao {{ background:{c['sf']}; border:1px solid {c['bd']}; border-radius:10px; }}
QLabel[mu="true"] {{ color:{c['mu']}; }}
QLabel[titulo="true"] {{ font-weight:600; }}
QLabel[secao="true"] {{ color:{c['mu']}; font-size:11px; font-weight:600; }}
QLabel[tom="ok"] {{ color:{c['ok']}; }} QLabel[tom="wn"] {{ color:{c['wn']}; }}
QLabel[tom="bad"] {{ color:{c['bad']}; }} QLabel[tom="inf"] {{ color:{c['inf']}; }} QLabel[tom="mu"] {{ color:{c['mu']}; }}
QLabel[pill="ok"] {{ color:{c['ok']}; background:{c['okb']}; border-radius:4px; padding:1px 7px; font-size:11px; font-weight:600; }}
QLabel[pill="wn"] {{ color:{c['wn']}; background:{c['wnb']}; border-radius:4px; padding:1px 7px; font-size:11px; font-weight:600; }}
QLabel[pill="bad"] {{ color:{c['bad']}; background:{c['badb']}; border-radius:4px; padding:1px 7px; font-size:11px; font-weight:600; }}
QLabel[pill="inf"] {{ color:{c['inf']}; background:{c['infb']}; border-radius:4px; padding:1px 7px; font-size:11px; font-weight:600; }}
QLabel[pill="mu"] {{ color:{c['mu']}; background:{c['sf2']}; border-radius:4px; padding:1px 7px; font-size:11px; font-weight:600; }}
QPushButton {{ background:{c['sf']}; border:1px solid {c['bd2']}; border-radius:6px; padding:6px 14px; }}
QPushButton:hover {{ background:{c['prb']}; border-color:{c['pr']}; }} QPushButton:pressed {{ background:{c['bd']}; }}
QPushButton:focus {{ border-color:{c['pr']}; }}
QPushButton:disabled {{ color:{c['mu']}; border-color:{c['bd']}; background:transparent; }}
QPushButton[primario="true"] {{ background:{c['pr']}; color:{c['prx']}; border:1px solid {c['pr']}; font-weight:600; }}
QPushButton[primario="true"]:hover {{ background:{c['pr']}; border-color:{c['tx']}; }}
QPushButton[primario="true"]:disabled {{ background:{c['sf2']}; color:{c['mu']}; border-color:{c['bd']}; }}
QPushButton[perigo="true"] {{ color:{c['bad']}; border-color:{c['bad']}; }}
QPushButton[perigo="true"]:hover {{ background:{c['badb']}; }}
QPushButton[filtro="true"]:checked {{ background:{c['prb']}; border-color:{c['pr']}; color:{c['pr']}; }}
QLineEdit, QComboBox, QSpinBox {{ background:{c['sf']}; border:1px solid {c['bd2']}; border-radius:6px; padding:5px 8px; min-height:20px; selection-background-color:{c['pr']}; selection-color:{c['prx']}; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color:{c['mu']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border:1px solid {c['pr']}; }}
QLineEdit:disabled, QComboBox:disabled {{ background:{c['sf2']}; color:{c['mu']}; }}
QComboBox {{ padding-right:26px; }}
QComboBox::drop-down {{ subcontrol-origin:padding; subcontrol-position:center right; width:24px; border:0; }}
QComboBox::down-arrow {{ image:url({seta}); width:14px; height:14px; }}
QPlainTextEdit {{ background:{c['code']}; border:0; padding:4px; }}
QTabWidget::pane {{ border:0; border-top:1px solid {c['bd']}; background:{c['bg']}; }}
QTabWidget {{ background:{c['sf']}; }}
QTabBar {{ background:{c['sf']}; }}
QTabBar::tab {{ padding:10px 20px; border:0; border-bottom:3px solid transparent; color:{c['mu']}; font-weight:500; }}
QTabBar::tab:selected {{ color:{c['pr']}; border-bottom:3px solid {c['pr']}; font-weight:700; }}
QTabBar::tab:hover:!selected {{ background:{c['sf2']}; color:{c['tx']}; }}
QTabBar::tab:disabled {{ color:{c['bd2']}; }}
QTabBar::tab:disabled:hover {{ background:transparent; }}
QListWidget, QTreeWidget, QTableWidget {{ background:{c['sf']}; border:0; outline:0; }}
QListWidget::item, QTreeWidget::item {{ padding:4px 6px; border-radius:5px; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background:{c['prb']}; color:{c['pr']}; }}
QTreeWidget::item:hover, QListWidget::item:hover {{ background:{c['sf2']}; }}
QHeaderView::section {{ background:{c['sf2']}; border:0; border-bottom:1px solid {c['bd2']}; padding:7px 10px; color:{c['mu']}; font-weight:700; }}
QTableWidget {{ gridline-color:{c['bd']}; alternate-background-color:{c['sf2']}; selection-background-color:{c['prb']}; selection-color:{c['tx']}; }}
QFrame#tile {{ background:{c['sf']}; border:1px solid {c['bd']}; border-radius:10px; }}
QFrame#tile:hover {{ border-color:{c['pr']}; background:{c['sf2']}; }}
QFrame#cabecalho {{ background:{c['sf']}; border-bottom:1px solid {c['bd']}; }}
QFrame#nav {{ background:{c['sf']}; border-right:1px solid {c['bd']}; }}
QPushButton[nav="true"] {{ text-align:left; border:0; border-radius:8px; padding:10px 14px; background:transparent; color:{c['mu']}; font-weight:500; }}
QPushButton[nav="true"]:hover {{ background:{c['sf2']}; }}
QPushButton[nav="true"]:checked {{ background:{c['prb']}; color:{c['pr']}; font-weight:600; }}
QPushButton[link="true"] {{ border:0; background:transparent; color:{c['pr']}; padding:2px 0; }}
QPushButton[link="true"]:hover {{ text-decoration:underline; background:transparent; }}
QCheckBox {{ spacing:8px; }}
QCheckBox::indicator {{ width:16px; height:16px; border:1.5px solid {c['bd2']}; border-radius:4px; background:{c['sf']}; }}
QCheckBox::indicator:hover {{ border-color:{c['pr']}; }}
QCheckBox::indicator:checked {{ background:{c['pr']}; border-color:{c['pr']}; image:url({chk}); }}
QCheckBox::indicator:disabled {{ background:{c['sf2']}; border-color:{c['bd']}; }}
QComboBox QAbstractItemView, QListView, QTreeView {{ background:{c['sf']}; color:{c['tx']}; border:1px solid {c['bd2']}; outline:0;
    selection-background-color:{c['prb']}; selection-color:{c['tx']}; }}
QComboBox QAbstractItemView::item {{ min-height:24px; padding:2px 8px; }}
QComboBox QAbstractItemView::item:selected {{ background:{c['prb']}; color:{c['tx']}; }}
QSplitter::handle {{ background:{c['bd']}; }}
QScrollBar:vertical {{ background:transparent; width:10px; }} QScrollBar::handle:vertical {{ background:{c['bd2']}; border-radius:5px; min-height:28px; }} QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background:{c['mu']}; }}
QScrollBar:horizontal {{ background:transparent; height:10px; }} QScrollBar::handle:horizontal {{ background:{c['bd2']}; border-radius:4px; min-width:24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
QToolTip {{ background:{c['sf']}; color:{c['tx']}; border:1px solid {c['bd2']}; }}
"""
