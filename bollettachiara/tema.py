"""Gestione centralizzata di temi (chiaro/scuro), palette WCAG AA, QSS e icone SVG.

Autore: Enrico Martini
Versione modulo: 0.0.1 (la versione applicativa resta in version.txt)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication

__author__ = "Enrico Martini"

PreferenzaTema = Literal["sistema", "chiaro", "scuro"]
NomeTema = Literal["chiaro", "scuro"]

_SVG_APP_FALLBACK = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#1e293b"/>'
    '<path d="M18 10 h28 v44 l-5 -4 -5 4 -5 -4 -5 4 -5 -4 -5 4 z" '
    'fill="none" stroke="#fb923c" stroke-width="3" stroke-linejoin="round"/>'
    '<line x1="23" y1="22" x2="41" y2="22" stroke="#fb923c" stroke-width="2.4" stroke-linecap="round"/>'
    '<line x1="23" y1="29" x2="41" y2="29" stroke="#fb923c" stroke-width="2.4" stroke-linecap="round"/>'
    '<path d="M34 34 l-6 9 h5 l-3 8 8 -11 h-5 z" fill="#fb923c"/>'
    "</svg>"
)

_ICONE_SVG: dict[str, str] = {
    "energia": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>'
        "</svg>"
    ),
    "acqua": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/>'
        "</svg>"
    ),
    "upload": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="17 8 12 3 7 8"/>'
        '<line x1="12" y1="3" x2="12" y2="15"/>'
        "</svg>"
    ),
    "export": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<line x1="12" y1="18" x2="12" y2="12"/>'
        '<polyline points="9 15 12 18 15 15"/>'
        "</svg>"
    ),
    "reset": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
        '<path d="M10 11v6"/><path d="M14 11v6"/>'
        '<path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>'
        "</svg>"
    ),
    "tabella": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="3" width="18" height="18" rx="2"/>'
        '<line x1="3" y1="9" x2="21" y2="9"/>'
        '<line x1="9" y1="21" x2="9" y2="9"/>'
        "</svg>"
    ),
    "costi": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<line x1="18" y1="20" x2="18" y2="10"/>'
        '<line x1="12" y1="20" x2="12" y2="4"/>'
        '<line x1="6" y1="20" x2="6" y2="14"/>'
        "</svg>"
    ),
    "consumi": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>'
        "</svg>"
    ),
    "avviso": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="CURRENT_COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>'
        '<line x1="12" y1="9" x2="12" y2="13"/>'
        '<line x1="12" y1="17" x2="12.01" y2="17"/>'
        "</svg>"
    ),
}


@dataclass(frozen=True)
class TemaPalette:
    """Token cromatici ad alto contrasto (WCAG AA) per tema chiaro o scuro."""

    nome: NomeTema
    bg_app: str
    bg_surface: str
    bg_subtle: str
    bg_hover: str
    bg_selected: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_text: str
    brand: str
    water: str
    success: str
    warning: str
    warning_bg: str
    warning_border: str
    danger_text: str
    danger_solid: str
    danger_bg: str
    chart_bar_energy: str
    chart_line_energy: str
    chart_bar_water: str
    chart_line_water: str
    chart_grid: str


TEMA_CHIARO = TemaPalette(
    nome="chiaro",
    bg_app="#F8FAFC",
    bg_surface="#FFFFFF",
    bg_subtle="#F1F5F9",
    bg_hover="#E2E8F0",
    bg_selected="#DBEAFE",
    border="#CBD5E1",
    border_strong="#94A3B8",
    text_primary="#0F172A",
    text_secondary="#334155",
    text_muted="#475569",
    accent="#1D4ED8",
    accent_hover="#1E40AF",
    accent_pressed="#1E3A8A",
    accent_text="#FFFFFF",
    brand="#C2410C",
    water="#0369A1",
    success="#15803D",
    warning="#92400E",
    warning_bg="#FEF3C7",
    warning_border="#D97706",
    danger_text="#B91C1C",
    danger_solid="#B91C1C",
    danger_bg="#FEE2E2",
    chart_bar_energy="#16A34A",
    chart_line_energy="#1D4ED8",
    chart_bar_water="#0284C7",
    chart_line_water="#0F766E",
    chart_grid="#CBD5E1",
)

TEMA_SCURO = TemaPalette(
    nome="scuro",
    bg_app="#0F172A",
    bg_surface="#1E293B",
    bg_subtle="#263348",
    bg_hover="#334155",
    bg_selected="#1E3A8A",
    border="#334155",
    border_strong="#475569",
    text_primary="#F8FAFC",
    text_secondary="#CBD5E1",
    text_muted="#94A3B8",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_pressed="#1E40AF",
    accent_text="#FFFFFF",
    brand="#FB923C",
    water="#38BDF8",
    success="#4ADE80",
    warning="#FBBF24",
    warning_bg="#451A03",
    warning_border="#D97706",
    danger_text="#F87171",
    danger_solid="#DC2626",
    danger_bg="#450A0A",
    chart_bar_energy="#22C55E",
    chart_line_energy="#60A5FA",
    chart_bar_water="#38BDF8",
    chart_line_water="#2DD4BF",
    chart_grid="#334155",
)


def ottieni_palette(nome: NomeTema) -> TemaPalette:
    """Restituisce la palette corrispondente al tema richiesto."""
    return TEMA_SCURO if nome == "scuro" else TEMA_CHIARO


def risolvi_nome_tema(preferenza: str, app: QApplication | None = None) -> NomeTema:
    """Risolve 'sistema', 'chiaro' o 'scuro' in un nome tema concreto."""
    if preferenza == "chiaro":
        return "chiaro"
    if preferenza == "scuro":
        return "scuro"
    istanza = app or QApplication.instance()
    if isinstance(istanza, QApplication):
        try:
            if istanza.styleHints().colorScheme() == Qt.ColorScheme.Dark:
                return "scuro"
        except AttributeError:
            pass
    return "chiaro"


def carica_template_qss() -> str:
    """Legge il file styles.qss adiacente al modulo (o dal bundle PyInstaller)."""
    candidati = [Path(__file__).with_name("styles.qss")]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidati.append(Path(meipass) / "bollettachiara" / "styles.qss")
    for percorso in candidati:
        if percorso.is_file():
            return percorso.read_text(encoding="utf-8")
    return ""


def genera_qss(palette: TemaPalette, template: str | None = None) -> str:
    """Sostituisce i segnaposto {{token}} nel template QSS con i colori della palette."""
    testo = template if template is not None else carica_template_qss()
    for campo in (
        "bg_app",
        "bg_surface",
        "bg_subtle",
        "bg_hover",
        "bg_selected",
        "border",
        "border_strong",
        "text_primary",
        "text_secondary",
        "text_muted",
        "accent",
        "accent_hover",
        "accent_pressed",
        "accent_text",
        "brand",
        "water",
        "success",
        "warning",
        "warning_bg",
        "warning_border",
        "danger_text",
        "danger_solid",
        "danger_bg",
    ):
        testo = testo.replace(f"{{{{{campo}}}}}", str(getattr(palette, campo)))
    return testo


def crea_qpalette(palette: TemaPalette) -> QPalette:
    """Costruisce una QPalette coerente per i widget nativi e i dialoghi di sistema."""
    qpal = QPalette()
    qpal.setColor(QPalette.ColorRole.Window, QColor(palette.bg_app))
    qpal.setColor(QPalette.ColorRole.WindowText, QColor(palette.text_primary))
    qpal.setColor(QPalette.ColorRole.Base, QColor(palette.bg_surface))
    qpal.setColor(QPalette.ColorRole.AlternateBase, QColor(palette.bg_app))
    qpal.setColor(QPalette.ColorRole.ToolTipBase, QColor(palette.bg_surface))
    qpal.setColor(QPalette.ColorRole.ToolTipText, QColor(palette.text_primary))
    qpal.setColor(QPalette.ColorRole.Text, QColor(palette.text_primary))
    qpal.setColor(QPalette.ColorRole.Button, QColor(palette.bg_surface))
    qpal.setColor(QPalette.ColorRole.ButtonText, QColor(palette.text_primary))
    qpal.setColor(QPalette.ColorRole.Highlight, QColor(palette.accent))
    qpal.setColor(QPalette.ColorRole.HighlightedText, QColor(palette.accent_text))
    qpal.setColor(QPalette.ColorRole.PlaceholderText, QColor(palette.text_muted))
    return qpal


def applica_tema(app: QApplication, preferenza: str = "sistema") -> TemaPalette:
    """Applica QPalette e QSS centralizzato all'intera QApplication."""
    nome = risolvi_nome_tema(preferenza, app)
    palette = ottieni_palette(nome)
    app.setPalette(crea_qpalette(palette))
    qss = genera_qss(palette)
    if qss:
        app.setStyleSheet(qss)
    return palette


def icona_svg(nome: str, colore: str, dimensione: int = 18) -> QIcon:
    """Renderizza un'icona SVG vettoriale nitida nel colore richiesto."""
    svg_raw = _ICONE_SVG.get(nome)
    if not svg_raw:
        return QIcon()
    svg_bytes = svg_raw.replace("CURRENT_COLOR", colore).encode("utf-8")
    return _render_svg_bytes(svg_bytes, dimensione)


def icona_app(dimensione: int = 64) -> QIcon:
    """Carica l'icona principale dell'applicazione da bollettachiara.svg con fallback."""
    candidati = [Path(__file__).resolve().parent.parent / "bollettachiara.svg"]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidati.append(Path(meipass) / "bollettachiara.svg")
    svg_bytes = _SVG_APP_FALLBACK.encode("utf-8")
    for percorso in candidati:
        if percorso.is_file():
            try:
                svg_bytes = percorso.read_bytes()
                break
            except OSError:
                pass
    return _render_svg_bytes(svg_bytes, dimensione)


def _render_svg_bytes(svg_bytes: bytes, dimensione: int) -> QIcon:
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    pixmap = QPixmap(dimensione, dimensione)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)
