"""Componente dedicato al Grafico Consumi: preparazione dati, rendering e interattività.

Autore: Enrico Martini
Versione modulo: 0.0.1 (la versione applicativa resta in version.txt)
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from matplotlib.artist import Artist
from matplotlib.axes import Axes
from matplotlib.backend_bases import Event, MouseEvent
from matplotlib.text import Annotation
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QResizeEvent
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .common import MplCanvas
from .tema import TEMA_CHIARO, TemaPalette

__author__ = "Enrico Martini"

TipoGrafico = Literal["barre", "linea"]


@dataclass(frozen=True)
class PuntoConsumo:
    """Singolo punto/barra della serie consumi con metriche comparative."""

    indice: int
    etichetta: str
    valore: float | None
    delta_precedente: float | None
    delta_prec_pct: float | None
    delta_media: float | None
    delta_media_pct: float | None


@dataclass(frozen=True)
class SerieConsumo:
    """Serie normalizzata pronta per il rendering del grafico consumi."""

    unita: str
    titolo: str
    etichetta_asse_y: str
    punti: tuple[PuntoConsumo, ...]
    media: float | None
    minimo: float | None
    massimo: float | None

    @property
    def disponibile(self) -> bool:
        """True se esiste almeno un valore numerico valido nella serie."""
        return any(p.valore is not None for p in self.punti)


def formatta_valore_consumo(valore: float, unita: str, compatto: bool = False) -> str:
    """Formatta un valore numerico di consumo in modo pulito e compatto."""
    if compatto and abs(valore) >= 10_000:
        return f"{valore / 1000:.1f}k"
    if abs(valore - round(valore)) < 1e-6:
        numero = f"{int(round(valore))}"
    elif abs(valore) >= 100:
        numero = f"{valore:.1f}".rstrip("0").rstrip(".")
    else:
        numero = f"{valore:.2f}".rstrip("0").rstrip(".")
    numero = numero.replace(".", ",")
    return numero if compatto else f"{numero} {unita}"


def _delta_e_percentuale(valore: float, riferimento: float | None) -> tuple[float | None, float | None]:
    if riferimento is None:
        return None, None
    diff = valore - riferimento
    pct = (diff / abs(riferimento) * 100.0) if abs(riferimento) > 1e-9 else None
    return diff, pct


def prepara_serie_consumo(
    etichette: Sequence[str],
    valori: Sequence[Decimal | float | None],
    unita: str,
    titolo: str,
    etichetta_asse_y: str,
) -> SerieConsumo:
    """Costruisce la serie consumi con media, min/max e scostamenti per ogni punto."""
    valori_float: list[float | None] = [float(v) if v is not None else None for v in valori]
    validi = [v for v in valori_float if v is not None]

    media = (sum(validi) / len(validi)) if validi else None
    minimo = min(validi) if validi else None
    massimo = max(validi) if validi else None

    punti: list[PuntoConsumo] = []
    for idx, (etichetta, val) in enumerate(zip(etichette, valori_float)):
        if val is None:
            punti.append(
                PuntoConsumo(
                    indice=idx,
                    etichetta=etichetta,
                    valore=None,
                    delta_precedente=None,
                    delta_prec_pct=None,
                    delta_media=None,
                    delta_media_pct=None,
                )
            )
            continue

        prec = valori_float[idx - 1] if idx > 0 else None
        d_prec, d_prec_pct = _delta_e_percentuale(val, prec)
        d_med, d_med_pct = _delta_e_percentuale(val, media)
        punti.append(
            PuntoConsumo(
                indice=idx,
                etichetta=etichetta,
                valore=val,
                delta_precedente=d_prec,
                delta_prec_pct=d_prec_pct,
                delta_media=d_med,
                delta_media_pct=d_med_pct,
            )
        )

    return SerieConsumo(
        unita=unita,
        titolo=titolo,
        etichetta_asse_y=etichetta_asse_y,
        punti=tuple(punti),
        media=media,
        minimo=minimo,
        massimo=massimo,
    )


def _formatta_scostamento(diff: float | None, pct: float | None, unita: str) -> str:
    if diff is None:
        return "—"
    if abs(diff) < 1e-9:
        return f"0 {unita}"
    segno = "+" if diff > 0 else "-"
    valore_str = formatta_valore_consumo(abs(diff), unita)
    if pct is None:
        return f"{segno}{valore_str}"
    return f"{segno}{valore_str} ({segno}{abs(pct):.1f}%)"


def formatta_tooltip_punto(punto: PuntoConsumo, unita: str, media: float | None) -> str:
    """Genera il testo multilinea del tooltip interattivo per il punto selezionato."""
    if punto.valore is None:
        return f"{punto.etichetta}\nDato non disponibile"
    righe = [
        f"{punto.etichetta}",
        f"Consumo: {formatta_valore_consumo(punto.valore, unita)}",
        f"vs prec.: {_formatta_scostamento(punto.delta_precedente, punto.delta_prec_pct, unita)}",
    ]
    if media is not None:
        righe.append(f"vs media: {_formatta_scostamento(punto.delta_media, punto.delta_media_pct, unita)}")
    return "\n".join(righe)


def calcola_passo_etichette(num_etichette: int, larghezza_px: float) -> int:
    """Calcola il passo delle etichette su asse X per evitare sovrapposizioni."""
    if num_etichette <= 1:
        return 1
    spazio_utile = max(120.0, larghezza_px - 90.0)
    max_etichette = max(2, int(spazio_utile // 76.0))
    if num_etichette <= max_etichette:
        return 1
    return max(1, math.ceil(num_etichette / max_etichette))


class GraficoConsumiCanvas(MplCanvas):
    """Canvas interattivo per serie di consumo mensile o per periodo."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent, width=6.0, height=4.0, dpi=100)
        self.setMinimumHeight(210)
        self._serie: SerieConsumo | None = None
        self._tipo: TipoGrafico = "barre"
        self._mostra_media: bool = True
        self._annotation: Annotation | None = None
        self._highlight: Artist | None = None
        self._bars_plot: list[Any] = []
        self._indice_attivo: int | None = None

        self.mpl_connect("motion_notify_event", self._on_mouse_move)
        self.mpl_connect("axes_leave_event", self._on_axes_leave)

    def imposta_opzioni(self, tipo: TipoGrafico, mostra_media: bool) -> None:
        """Aggiorna modalità grafica e visibilità della media ridisegnando la serie."""
        cambiato = (self._tipo != tipo) or (self._mostra_media != mostra_media)
        self._tipo = tipo
        self._mostra_media = mostra_media
        if cambiato and self._serie is not None:
            self._disegna_serie()

    def applica_tema(self, palette: TemaPalette, ridisegna: bool = True) -> None:
        super().applica_tema(palette, ridisegna=False)
        if ridisegna and self._serie is not None:
            self._disegna_serie()
        elif ridisegna:
            self.draw_idle()

    def pulisci(self) -> None:
        """Svuota serie, annotazioni e assi senza lasciare residui."""
        self._serie = None
        self._bars_plot = []
        self._indice_attivo = None
        self._rimuovi_tooltip(ridisegna=False)
        self.axes.clear()
        self.applica_tema(self._palette, ridisegna=False)
        self.draw_idle()

    def aggiorna_serie(self, serie: SerieConsumo) -> None:
        """Imposta una nuova serie di consumo e la disegna."""
        self._serie = serie
        self._disegna_serie()

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        if self._serie is not None and self._serie.disponibile:
            self._aggiorna_ticks_asse_x(self.axes, self._serie)
            self.fig.tight_layout(pad=1.6)
            self.draw_idle()

    def _disegna_serie(self) -> None:
        self._bars_plot = []
        self._indice_attivo = None
        self._rimuovi_tooltip(ridisegna=False)

        serie = self._serie
        if serie is None or not serie.disponibile:
            self.pulisci()
            return

        ax = self.prepara_grafico(serie.titolo)
        ax.set_ylabel(serie.etichetta_asse_y, fontsize=10, fontweight="bold", color=self._palette.text_secondary)
        ax.set_axisbelow(True)
        ax.grid(True, axis="y", linestyle="--", color=self._palette.chart_grid, alpha=0.65)

        punti_validi = [p for p in serie.punti if p.valore is not None]
        x_validi = [p.indice for p in punti_validi]
        y_validi = [p.valore for p in punti_validi if p.valore is not None]

        colore_principale = self._palette.accent if self._palette.nome == "chiaro" else self._palette.chart_line_energy
        if serie.unita == "m³":
            colore_principale = self._palette.chart_bar_water

        if self._tipo == "barre":
            bars = ax.bar(
                x_validi,
                y_validi,
                width=0.62,
                color=colore_principale,
                alpha=0.88,
                edgecolor=colore_principale,
                linewidth=0.8,
                zorder=3,
            )
            self._bars_plot = list(bars)
        else:
            y_linea = [p.valore if p.valore is not None else float("nan") for p in serie.punti]
            x_tutti = [p.indice for p in serie.punti]
            ax.plot(
                x_tutti,
                y_linea,
                marker="o",
                markersize=7 if len(x_validi) <= 1 else 5.5,
                markerfacecolor=self._palette.bg_surface,
                markeredgewidth=2.0,
                color=colore_principale,
                linewidth=2.3,
                zorder=3,
            )
            if len(x_validi) > 1:
                ax.fill_between(x_tutti, y_linea, color=colore_principale, alpha=0.12, zorder=2)

        self._configura_limiti_y(ax, y_validi, serie.media if self._mostra_media else None)
        self._disegna_etichette_valori(ax, punti_validi, serie.unita)

        if self._mostra_media and serie.media is not None:
            self._disegna_linea_media(ax, serie.media, serie.unita, len(serie.punti))

        self._aggiorna_ticks_asse_x(ax, serie)
        self.fig.tight_layout(pad=1.6)
        self.draw_idle()

    def _configura_limiti_y(self, ax: Axes, y_validi: list[float], media: float | None) -> None:
        valori = list(y_validi)
        if media is not None:
            valori.append(media)
        y_min_dati = min(valori)
        y_max_dati = max(valori)

        if abs(y_max_dati) < 1e-9 and abs(y_min_dati) < 1e-9:
            ax.set_ylim(0.0, 1.0)
            return

        if y_min_dati >= 0.0:
            ax.set_ylim(0.0, y_max_dati * 1.22 if y_max_dati > 0 else 1.0)
        else:
            margine = max(1.0, (y_max_dati - y_min_dati) * 0.18)
            ax.set_ylim(y_min_dati - margine, y_max_dati + margine)

    def _disegna_etichette_valori(self, ax: Axes, punti_validi: list[PuntoConsumo], unita: str) -> None:
        n = len(punti_validi)
        if n == 0:
            return
        passo = 1 if n <= 12 else max(2, math.ceil(n / 10))
        y_low, y_high = ax.get_ylim()
        span = max(1e-6, y_high - y_low)

        valori = [p.valore for p in punti_validi if p.valore is not None]
        idx_max = max(punti_validi, key=lambda p: p.valore if p.valore is not None else float("-inf")).indice
        idx_min = min(punti_validi, key=lambda p: p.valore if p.valore is not None else float("inf")).indice

        for pos, punto in enumerate(punti_validi):
            if punto.valore is None:
                continue
            mostra = (pos % passo == 0) or (punto.indice in (idx_max, idx_min)) or (pos == n - 1)
            if not mostra and valori:
                continue
            testo = formatta_valore_consumo(punto.valore, unita, compatto=True)
            offset_y = 6 if punto.valore >= 0 else -12
            va = "bottom" if punto.valore >= 0 else "top"
            if self._tipo == "linea" and abs(punto.valore - y_high) < span * 0.08:
                offset_y = -13
                va = "top"
            ax.annotate(
                testo,
                (punto.indice, punto.valore),
                textcoords="offset points",
                xytext=(0, offset_y),
                ha="center",
                va=va,
                fontsize=8.5,
                fontweight="bold" if n <= 12 else "normal",
                color=self._palette.text_primary,
                zorder=4,
            )

    def _disegna_linea_media(self, ax: Axes, media: float, unita: str, tot_punti: int) -> None:
        colore_media = self._palette.brand if self._palette.nome == "chiaro" else self._palette.warning
        ax.axhline(
            media,
            color=colore_media,
            linestyle="--",
            linewidth=1.5,
            alpha=0.9,
            zorder=2,
        )
        etichetta_media = f"Media: {formatta_valore_consumo(media, unita)}"
        x_ancora = max(0.0, tot_punti - 1) + 0.35
        if tot_punti <= 1:
            x_ancora = 0.38
        ax.annotate(
            etichetta_media,
            xy=(x_ancora, media),
            xytext=(0, 5),
            textcoords="offset points",
            ha="right",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
            color=colore_media,
            bbox={
                "boxstyle": "round,pad=0.25",
                "facecolor": self._palette.bg_surface,
                "edgecolor": colore_media,
                "alpha": 0.92,
                "linewidth": 0.8,
            },
            zorder=4,
        )

    def _aggiorna_ticks_asse_x(self, ax: Axes, serie: SerieConsumo) -> None:
        n = len(serie.punti)
        if n == 0:
            return
        passo = calcola_passo_etichette(n, float(self.width() or 600))
        posizioni = [p.indice for idx, p in enumerate(serie.punti) if idx % passo == 0 or idx == n - 1]
        if len(posizioni) >= 2 and (posizioni[-1] - posizioni[-2]) < passo * 0.5 and n > 2:
            posizioni.pop(-2)
        etichette = [serie.punti[i].etichetta for i in posizioni]
        ax.set_xticks(posizioni, etichette)
        rotazione = 0 if (len(posizioni) <= 6 and (self.width() or 600) >= 620) else 28
        ax.tick_params(axis="x", rotation=rotazione, labelsize=9)
        ax.set_xlim(-0.55, max(0.55, n - 0.45))

    def _on_axes_leave(self, _event: Event) -> None:
        self._rimuovi_tooltip(ridisegna=True)

    def _on_mouse_move(self, event: Event) -> None:
        if not isinstance(event, MouseEvent):
            return
        if event.inaxes is not self.axes or self._serie is None or not self._serie.disponibile:
            self._rimuovi_tooltip(ridisegna=True)
            return

        punto = self._trova_punto_vicino(event)
        if punto is None or punto.valore is None:
            self._rimuovi_tooltip(ridisegna=True)
            return

        if self._indice_attivo == punto.indice and self._annotation is not None:
            return

        self._mostra_tooltip(punto)

    def _trova_punto_vicino(self, event: MouseEvent) -> PuntoConsumo | None:
        if self._serie is None or event.x is None or event.y is None:
            return None

        if self._tipo == "barre" and self._bars_plot:
            validi = [p for p in self._serie.punti if p.valore is not None]
            for bar, punto in zip(self._bars_plot, validi):
                contiene, _ = bar.contains(event)
                if contiene:
                    return punto
            return None

        migliore: PuntoConsumo | None = None
        dist_min = 30.0
        for punto in self._serie.punti:
            if punto.valore is None:
                continue
            px, py = self.axes.transData.transform((punto.indice, punto.valore))
            dist = math.hypot(px - event.x, py - event.y)
            if dist <= dist_min:
                dist_min = dist
                migliore = punto
        return migliore

    def _mostra_tooltip(self, punto: PuntoConsumo) -> None:
        if self._serie is None or punto.valore is None:
            return
        self._rimuovi_tooltip(ridisegna=False)
        self._indice_attivo = punto.indice

        testo = formatta_tooltip_punto(punto, self._serie.unita, self._serie.media)
        n = len(self._serie.punti)
        offset_x = -12 if punto.indice >= max(1, n - 2) else 12
        ha = "right" if offset_x < 0 else "left"

        y_low, y_high = self.axes.get_ylim()
        vicino_cima = punto.valore > (y_low + (y_high - y_low) * 0.72)
        offset_y = -14 if vicino_cima else 14
        va = "top" if vicino_cima else "bottom"

        self._highlight = self.axes.scatter(
            [punto.indice],
            [punto.valore],
            s=90,
            facecolor=self._palette.brand,
            edgecolor=self._palette.bg_surface,
            linewidth=2.0,
            zorder=5,
        )

        self._annotation = self.axes.annotate(
            testo,
            xy=(punto.indice, punto.valore),
            xytext=(offset_x, offset_y),
            textcoords="offset points",
            ha=ha,
            va=va,
            fontsize=9,
            color=self._palette.text_primary,
            bbox={
                "boxstyle": "round,pad=0.5",
                "facecolor": self._palette.bg_surface,
                "edgecolor": self._palette.border_strong,
                "linewidth": 1.0,
                "alpha": 0.97,
            },
            arrowprops={
                "arrowstyle": "->",
                "color": self._palette.border_strong,
                "lw": 1.0,
            },
            zorder=6,
        )
        self.draw_idle()

    def _rimuovi_tooltip(self, ridisegna: bool) -> None:
        modificato = False
        if self._annotation is not None:
            self._annotation.remove()
            self._annotation = None
            modificato = True
        if self._highlight is not None:
            self._highlight.remove()
            self._highlight = None
            modificato = True
        if self._indice_attivo is not None:
            self._indice_attivo = None
            modificato = True
        if ridisegna and modificato:
            self.draw_idle()


class VistaGraficoConsumi(QWidget):
    """Vista completa per la tab Grafico Consumi (Energia multi-unità o Acqua)."""

    def __init__(self, chiavi_serie: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._chiavi: tuple[str, ...] = tuple(chiavi_serie)
        self._palette: TemaPalette = TEMA_CHIARO
        self._tipo_grafico: TipoGrafico = "barre"
        self._mostra_media: bool = True
        self._ultime_serie: dict[str, SerieConsumo] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Barra compatta controlli del grafico
        self.toolbar = QFrame(self)
        self.toolbar.setObjectName("ChartToolbar")
        bar_layout = QHBoxLayout(self.toolbar)
        bar_layout.setContentsMargins(8, 6, 8, 6)
        bar_layout.setSpacing(12)

        switch_box = QFrame(self.toolbar)
        switch_box.setObjectName("NavSwitch")
        switch_layout = QHBoxLayout(switch_box)
        switch_layout.setContentsMargins(3, 3, 3, 3)
        switch_layout.setSpacing(4)

        self.btn_barre = QPushButton("Barre")
        self.btn_barre.setProperty("variant", "segmented")
        self.btn_barre.setCheckable(True)
        self.btn_barre.setChecked(True)

        self.btn_linea = QPushButton("Linea")
        self.btn_linea.setProperty("variant", "segmented")
        self.btn_linea.setCheckable(True)

        self._gruppo_tipo = QButtonGroup(self)
        self._gruppo_tipo.setExclusive(True)
        self._gruppo_tipo.addButton(self.btn_barre)
        self._gruppo_tipo.addButton(self.btn_linea)
        self._gruppo_tipo.buttonClicked.connect(self._on_cambia_tipo)

        switch_layout.addWidget(self.btn_barre)
        switch_layout.addWidget(self.btn_linea)
        bar_layout.addWidget(switch_box)

        self.chk_media = QCheckBox("Mostra media mensile")
        self.chk_media.setChecked(True)
        self.chk_media.toggled.connect(self._on_toggle_media)
        bar_layout.addWidget(self.chk_media)

        bar_layout.addStretch()

        self.lbl_riepilogo = QLabel("")
        self.lbl_riepilogo.setObjectName("ChartSummaryPill")
        self.lbl_riepilogo.hide()
        bar_layout.addWidget(self.lbl_riepilogo)

        layout.addWidget(self.toolbar)
        self.toolbar.setEnabled(False)

        self.lbl_vuoto = QLabel("Nessun consumo con periodo e unità riconosciuti.")
        self.lbl_vuoto.setObjectName("ChartEmptyLabel")
        self.lbl_vuoto.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_vuoto.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.lbl_vuoto, stretch=1)

        self.splitter_grafici = QSplitter(Qt.Orientation.Vertical, self)
        self.splitter_grafici.setChildrenCollapsible(False)
        self.splitter_grafici.hide()

        self.canvases: dict[str, GraficoConsumiCanvas] = {}
        for chiave in self._chiavi:
            canvas = GraficoConsumiCanvas(self.splitter_grafici)
            canvas.hide()
            self.canvases[chiave] = canvas
            self.splitter_grafici.addWidget(canvas)

        layout.addWidget(self.splitter_grafici, stretch=1)

    def applica_tema(self, palette: TemaPalette) -> None:
        """Propaga il tema corrente ai canvas."""
        self._palette = palette
        for canvas in self.canvases.values():
            canvas.applica_tema(palette)

    def pulisci(self, messaggio_vuoto: str = "Nessun consumo con periodo e unità riconosciuti.") -> None:
        """Ripristina stato vuoto senza residui visivi."""
        self._ultime_serie = {}
        for canvas in self.canvases.values():
            canvas.pulisci()
            canvas.hide()
        self.splitter_grafici.hide()
        self.lbl_riepilogo.hide()
        self.lbl_vuoto.setText(messaggio_vuoto)
        self.lbl_vuoto.show()
        self.toolbar.setEnabled(False)

    def aggiorna_serie(
        self,
        serie_per_chiave: dict[str, SerieConsumo],
        messaggio_vuoto: str = "Nessun consumo con periodo e unità riconosciuti.",
    ) -> None:
        """Aggiorna i grafici visibili, occupando tutto lo spazio disponibile."""
        self._ultime_serie = dict(serie_per_chiave)
        attivi: list[GraficoConsumiCanvas] = []
        parti_pill: list[str] = []

        for chiave in self._chiavi:
            canvas = self.canvases[chiave]
            serie = serie_per_chiave.get(chiave)
            if serie is not None and serie.disponibile:
                canvas.imposta_opzioni(self._tipo_grafico, self._mostra_media)
                canvas.aggiorna_serie(serie)
                canvas.show()
                attivi.append(canvas)
                if serie.media is not None:
                    parti_pill.append(f"Media {serie.unita}: {formatta_valore_consumo(serie.media, serie.unita)}")
            else:
                canvas.pulisci()
                canvas.hide()

        if not attivi:
            self.pulisci(messaggio_vuoto)
            return

        self.toolbar.setEnabled(True)
        self.lbl_vuoto.hide()
        self.splitter_grafici.show()
        if len(attivi) > 1:
            self.splitter_grafici.setSizes([1, 1])

        if parti_pill:
            self.lbl_riepilogo.setText("  •  ".join(parti_pill))
            self.lbl_riepilogo.show()
        else:
            self.lbl_riepilogo.hide()

    def _on_cambia_tipo(self) -> None:
        nuovo_tipo: TipoGrafico = "linea" if self.btn_linea.isChecked() else "barre"
        if nuovo_tipo == self._tipo_grafico:
            return
        self._tipo_grafico = nuovo_tipo
        for canvas in self.canvases.values():
            if canvas.isVisible():
                canvas.imposta_opzioni(self._tipo_grafico, self._mostra_media)

    def _on_toggle_media(self, attivo: bool) -> None:
        self._mostra_media = attivo
        for canvas in self.canvases.values():
            if canvas.isVisible():
                canvas.imposta_opzioni(self._tipo_grafico, self._mostra_media)
