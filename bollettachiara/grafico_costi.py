"""Componente dedicato al Grafico Costi: preparazione dati, formattazione Euro e interattività.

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
from matplotlib.ticker import FuncFormatter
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
    QVBoxLayout,
    QWidget,
)

from .common import MplCanvas
from .grafico_consumi import calcola_passo_etichette
from .tema import TEMA_CHIARO, TemaPalette

__author__ = "Enrico Martini"

TipoGraficoCosti = Literal["barre", "linea"]


@dataclass(frozen=True)
class PuntoCosto:
    """Singolo punto/barra della serie costi con metriche comparative e dettagli."""

    indice: int
    etichetta: str
    valore: float | None
    delta_precedente: float | None
    delta_prec_pct: float | None
    delta_media: float | None
    delta_media_pct: float | None
    dettagli: tuple[str, ...] = ()


@dataclass(frozen=True)
class SerieCosti:
    """Serie normalizzata pronta per il rendering del grafico costi."""

    titolo: str
    etichetta_asse_y: str
    suffisso_unita: str
    decimali: int
    punti: tuple[PuntoCosto, ...]
    media: float | None
    totale: float | None

    @property
    def disponibile(self) -> bool:
        """True se esiste almeno un importo numerico valido nella serie."""
        return any(p.valore is not None for p in self.punti)


def formatta_euro(
    valore: float,
    decimali: int = 2,
    suffisso: str = "",
    compatto: bool = False,
) -> str:
    """Formatta un importo in Euro in stile italiano (es. € 52,02 o -€ 25,00)."""
    negativo = valore < -1e-9
    assoluto = abs(valore)

    if compatto and assoluto >= 10_000:
        cifre = f"{assoluto / 1000:.1f}".replace(".", ",")
        corpo = f"€ {cifre}k"
    else:
        fmt = f"{{:,.{decimali}f}}"
        cifre = fmt.format(assoluto).replace(",", "_").replace(".", ",").replace("_", ".")
        corpo = f"€ {cifre}"

    prefisso = "-" if negativo else ""
    return f"{prefisso}{corpo}{suffisso}"


def _formatta_tick_euro(valore: float, decimali_asse: int) -> str:
    """Formatta i valori sull'asse Y in Euro con precisione uniforme sull'asse."""
    negativo = valore < -1e-9
    assoluto = abs(valore)
    if decimali_asse == 0:
        cifre = f"{int(round(assoluto)):,}".replace(",", ".")
    else:
        cifre = f"{assoluto:,.{decimali_asse}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{'-' if negativo else ''}€ {cifre}"


def _delta_e_percentuale(valore: float, riferimento: float | None) -> tuple[float | None, float | None]:
    if riferimento is None:
        return None, None
    diff = valore - riferimento
    pct = (diff / abs(riferimento) * 100.0) if abs(riferimento) > 1e-9 else None
    return diff, pct


def prepara_serie_costi(
    etichette: Sequence[str],
    valori: Sequence[Decimal | float | None],
    titolo: str,
    etichetta_asse_y: str = "Importo (€)",
    suffisso_unita: str = "",
    decimali: int = 2,
    dettagli_per_punto: Sequence[Sequence[str]] | None = None,
    calcola_totale: bool = True,
) -> SerieCosti:
    """Costruisce la serie costi con media, totale opzionale, scostamenti e dettagli."""
    valori_float: list[float | None] = [float(v) if v is not None else None for v in valori]
    validi = [v for v in valori_float if v is not None]

    media = (sum(validi) / len(validi)) if validi else None
    totale = sum(validi) if (validi and calcola_totale) else None

    punti: list[PuntoCosto] = []
    for idx, (etichetta, val) in enumerate(zip(etichette, valori_float)):
        dettagli = tuple(dettagli_per_punto[idx]) if dettagli_per_punto and idx < len(dettagli_per_punto) else ()
        if val is None:
            punti.append(
                PuntoCosto(
                    indice=idx,
                    etichetta=etichetta,
                    valore=None,
                    delta_precedente=None,
                    delta_prec_pct=None,
                    delta_media=None,
                    delta_media_pct=None,
                    dettagli=dettagli,
                )
            )
            continue

        prec = valori_float[idx - 1] if idx > 0 else None
        d_prec, d_prec_pct = _delta_e_percentuale(val, prec)
        d_med, d_med_pct = _delta_e_percentuale(val, media)
        punti.append(
            PuntoCosto(
                indice=idx,
                etichetta=etichetta,
                valore=val,
                delta_precedente=d_prec,
                delta_prec_pct=d_prec_pct,
                delta_media=d_med,
                delta_media_pct=d_med_pct,
                dettagli=dettagli,
            )
        )

    return SerieCosti(
        titolo=titolo,
        etichetta_asse_y=etichetta_asse_y,
        suffisso_unita=suffisso_unita,
        decimali=decimali,
        punti=tuple(punti),
        media=media,
        totale=totale,
    )


def _formatta_scostamento_euro(
    diff: float | None,
    pct: float | None,
    decimali: int,
    suffisso: str,
) -> str:
    if diff is None:
        return "—"
    if abs(diff) < 1e-9:
        return formatta_euro(0.0, decimali=decimali, suffisso=suffisso)
    segno = "+" if diff > 0 else "-"
    valore_str = formatta_euro(abs(diff), decimali=decimali, suffisso=suffisso)
    if pct is None:
        return f"{segno}{valore_str}"
    return f"{segno}{valore_str} ({segno}{abs(pct):.1f}%)"


def formatta_tooltip_costo(
    punto: PuntoCosto,
    decimali: int = 2,
    suffisso_unita: str = "",
    media: float | None = None,
) -> str:
    """Genera il testo multilinea del tooltip interattivo per un punto costo."""
    if punto.valore is None:
        return f"{punto.etichetta}\nImporto non disponibile"

    delta_prec = _formatta_scostamento_euro(
        punto.delta_precedente,
        punto.delta_prec_pct,
        decimali,
        suffisso_unita,
    )
    righe = [
        f"{punto.etichetta}",
        f"Costo: {formatta_euro(punto.valore, decimali=decimali, suffisso=suffisso_unita)}",
        f"vs prec.: {delta_prec}",
    ]
    if media is not None:
        delta_med = _formatta_scostamento_euro(
            punto.delta_media,
            punto.delta_media_pct,
            decimali,
            suffisso_unita,
        )
        righe.append(f"vs media: {delta_med}")
    if punto.dettagli:
        righe.extend(punto.dettagli)
    return "\n".join(righe)


class GraficoCostiCanvas(MplCanvas):
    """Canvas interattivo per serie storiche dei costi in Euro."""

    def __init__(self, parent: QWidget | None = None, colore_principale_chiave: str = "energy") -> None:
        super().__init__(parent=parent, width=6.0, height=4.0, dpi=100)
        self.setMinimumHeight(210)
        self._colore_chiave = colore_principale_chiave
        self._serie: SerieCosti | None = None
        self._tipo: TipoGraficoCosti = "barre"
        self._mostra_media: bool = True
        self._annotation: Annotation | None = None
        self._highlight: Artist | None = None
        self._bars_plot: list[Any] = []
        self._indice_attivo: int | None = None

        self.mpl_connect("motion_notify_event", self._on_mouse_move)
        self.mpl_connect("axes_leave_event", self._on_axes_leave)

    def imposta_opzioni(self, tipo: TipoGraficoCosti, mostra_media: bool) -> None:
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

    def aggiorna_serie(self, serie: SerieCosti) -> None:
        """Imposta una nuova serie di costi e la renderizza."""
        self._serie = serie
        self._disegna_serie()

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        if self._serie is not None and self._serie.disponibile:
            self._aggiorna_ticks_asse_x(self.axes, self._serie)
            self.fig.tight_layout(pad=1.6)
            self.draw_idle()

    def _colore_serie(self) -> str:
        if self._colore_chiave == "water":
            return self._palette.chart_bar_water
        return self._palette.chart_bar_energy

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

        colore_pos = self._colore_serie()
        colore_neg = self._palette.accent

        if any(v < 0 for v in y_validi):
            ax.axhline(0.0, color=self._palette.border_strong, linewidth=1.0, zorder=2)

        if self._tipo == "barre":
            colori_barre = [colore_neg if v < 0 else colore_pos for v in y_validi]
            bars = ax.bar(
                x_validi,
                y_validi,
                width=0.62,
                color=colori_barre,
                alpha=0.88,
                edgecolor=colori_barre,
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
                color=colore_pos,
                linewidth=2.3,
                zorder=3,
            )
            if len(x_validi) > 1:
                ax.fill_between(x_tutti, y_linea, 0.0, color=colore_pos, alpha=0.12, zorder=2)

        self._configura_asse_y(ax, y_validi, serie.media if self._mostra_media else None)
        self._disegna_etichette_valori(ax, punti_validi, serie.decimali)

        if self._mostra_media and serie.media is not None:
            self._disegna_linea_media(ax, serie, len(serie.punti))

        self._aggiorna_ticks_asse_x(ax, serie)
        self.fig.tight_layout(pad=1.6)
        self.draw_idle()

    def _configura_asse_y(self, ax: Axes, y_validi: list[float], media: float | None) -> None:
        valori = list(y_validi)
        if media is not None:
            valori.append(media)
        y_min_dati = min(valori)
        y_max_dati = max(valori)

        if abs(y_max_dati) < 1e-9 and abs(y_min_dati) < 1e-9:
            ax.set_ylim(0.0, 1.0)
            decimali_asse = 2
        elif y_min_dati >= 0.0:
            fattore = 1.26 if media is not None else 1.22
            y_sup = y_max_dati * fattore if y_max_dati > 0 else 1.0
            ax.set_ylim(0.0, y_sup)
            decimali_asse = 2 if y_sup < 10.0 else 0
        elif y_max_dati <= 0.0:
            margine = max(1.0, abs(y_min_dati) * 0.24)
            ax.set_ylim(y_min_dati - margine, max(1.0, margine * 0.35))
            decimali_asse = 2 if abs(y_min_dati) < 10.0 else 0
        else:
            margine = max(1.0, (y_max_dati - y_min_dati) * 0.22)
            ax.set_ylim(y_min_dati - margine, y_max_dati + margine)
            decimali_asse = 2 if (y_max_dati - y_min_dati) < 10.0 else 0

        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _pos: _formatta_tick_euro(float(v), decimali_asse)))

    def _disegna_etichette_valori(self, ax: Axes, punti_validi: list[PuntoCosto], decimali: int) -> None:
        n = len(punti_validi)
        if n == 0:
            return
        passo = 1 if n <= 12 else max(2, math.ceil(n / 10))
        y_low, y_high = ax.get_ylim()
        span = max(1e-6, y_high - y_low)

        idx_max = max(punti_validi, key=lambda p: p.valore if p.valore is not None else float("-inf")).indice
        idx_min = min(punti_validi, key=lambda p: p.valore if p.valore is not None else float("inf")).indice

        for pos, punto in enumerate(punti_validi):
            if punto.valore is None:
                continue
            mostra = (pos % passo == 0) or (punto.indice in (idx_max, idx_min)) or (pos == n - 1)
            if not mostra:
                continue
            testo = formatta_euro(punto.valore, decimali=decimali, compatto=n > 12)
            offset_y = 6 if punto.valore >= 0 else -7
            va = "bottom" if punto.valore >= 0 else "top"
            if self._tipo == "linea" and punto.valore >= 0 and abs(punto.valore - y_high) < span * 0.08:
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

    def _intervallo_etichetta_punto(self, valore: float, span: float) -> tuple[float, float]:
        if valore >= 0:
            return (valore, valore + span * 0.14)
        return (valore - span * 0.14, valore)

    def _zona_media_libera(
        self,
        punti_vicini: list[PuntoCosto],
        y_badge_low: float,
        y_badge_high: float,
        span: float,
    ) -> bool:
        for p in punti_vicini:
            if p.valore is None:
                continue
            p_low, p_high = self._intervallo_etichetta_punto(p.valore, span)
            if not (y_badge_high < p_low or y_badge_low > p_high):
                return False
        return True

    def _disegna_linea_media(self, ax: Axes, serie: SerieCosti, tot_punti: int) -> None:
        if serie.media is None:
            return
        media = serie.media
        colore_media = self._palette.brand if self._palette.nome == "chiaro" else self._palette.warning
        ax.axhline(
            media,
            color=colore_media,
            linestyle="--",
            linewidth=1.5,
            alpha=0.9,
            zorder=2,
        )
        etichetta_media = (
            f"Media: {formatta_euro(media, decimali=serie.decimali, suffisso=serie.suffisso_unita)}"
        )

        y_low, y_high = ax.get_ylim()
        span = max(1e-6, y_high - y_low)
        punti_validi = [p for p in serie.punti if p.valore is not None]
        punti_destra = [p for p in punti_validi if p.indice >= max(0, tot_punti - 2)]
        punti_sinistra = [p for p in punti_validi if p.indice <= min(1, max(0, tot_punti - 1))]

        sopra_ok = media + span * 0.15 < y_high
        sotto_ok = media - span * 0.15 > y_low

        scelta: tuple[float, int, str, str] | None = None
        if tot_punti >= 2:
            x_dx = (tot_punti - 1) + 0.35
            x_sx = -0.35
            if sopra_ok and self._zona_media_libera(punti_destra, media - span * 0.01, media + span * 0.15, span):
                scelta = (x_dx, 5, "right", "bottom")
            elif sopra_ok and self._zona_media_libera(punti_sinistra, media - span * 0.01, media + span * 0.15, span):
                scelta = (x_sx, 5, "left", "bottom")
            elif sotto_ok and self._zona_media_libera(punti_destra, media - span * 0.15, media + span * 0.01, span):
                scelta = (x_dx, -5, "right", "top")
            elif sotto_ok and self._zona_media_libera(punti_sinistra, media - span * 0.15, media + span * 0.01, span):
                scelta = (x_sx, -5, "left", "top")

        bbox_style = {
            "boxstyle": "round,pad=0.25",
            "facecolor": self._palette.bg_surface,
            "edgecolor": colore_media,
            "alpha": 0.94,
            "linewidth": 0.8,
        }

        if scelta is not None:
            x_ancora, offset_y, ha, va = scelta
            ax.annotate(
                etichetta_media,
                xy=(x_ancora, media),
                xytext=(0, offset_y),
                textcoords="offset points",
                ha=ha,
                va=va,
                fontsize=8.5,
                fontweight="bold",
                color=colore_media,
                bbox=bbox_style,
                zorder=4,
            )
            return

        ax.annotate(
            f"--  {etichetta_media}",
            xy=(0.99, 0.98),
            xycoords="axes fraction",
            ha="right",
            va="top",
            fontsize=8.5,
            fontweight="bold",
            color=colore_media,
            bbox=bbox_style,
            zorder=4,
        )

    def _aggiorna_ticks_asse_x(self, ax: Axes, serie: SerieCosti) -> None:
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

    def _trova_punto_vicino(self, event: MouseEvent) -> PuntoCosto | None:
        if self._serie is None or event.x is None or event.y is None:
            return None

        if self._tipo == "barre" and self._bars_plot:
            validi = [p for p in self._serie.punti if p.valore is not None]
            for bar, punto in zip(self._bars_plot, validi):
                contiene, _ = bar.contains(event)
                if contiene:
                    return punto
            return None

        migliore: PuntoCosto | None = None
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

    def _mostra_tooltip(self, punto: PuntoCosto) -> None:
        if self._serie is None or punto.valore is None:
            return
        self._rimuovi_tooltip(ridisegna=False)
        self._indice_attivo = punto.indice

        testo = formatta_tooltip_costo(
            punto,
            decimali=self._serie.decimali,
            suffisso_unita=self._serie.suffisso_unita,
            media=self._serie.media,
        )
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


class VistaGraficoCosti(QWidget):
    """Vista completa per la tab Grafico Costi, armonizzata con VistaGraficoConsumi."""

    def __init__(
        self,
        colore_principale_chiave: str = "energy",
        etichetta_media: str = "Mostra media mensile",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette: TemaPalette = TEMA_CHIARO
        self._tipo_grafico: TipoGraficoCosti = "barre"
        self._mostra_media: bool = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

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

        self.chk_media = QCheckBox(etichetta_media)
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

        self.lbl_vuoto = QLabel("Nessun costo con periodo riconosciuto.")
        self.lbl_vuoto.setObjectName("ChartEmptyLabel")
        self.lbl_vuoto.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_vuoto.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.lbl_vuoto, stretch=1)

        self.canvas = GraficoCostiCanvas(self, colore_principale_chiave=colore_principale_chiave)
        self.canvas.hide()
        layout.addWidget(self.canvas, stretch=1)

    def applica_tema(self, palette: TemaPalette) -> None:
        """Propaga il tema corrente al canvas."""
        self._palette = palette
        self.canvas.applica_tema(palette)

    def pulisci(self, messaggio_vuoto: str = "Nessun costo con periodo riconosciuto.") -> None:
        """Ripristina stato vuoto senza residui visivi."""
        self.canvas.pulisci()
        self.canvas.hide()
        self.lbl_riepilogo.hide()
        self.lbl_vuoto.setText(messaggio_vuoto)
        self.lbl_vuoto.show()
        self.toolbar.setEnabled(False)

    def aggiorna_serie(
        self,
        serie: SerieCosti,
        messaggio_vuoto: str = "Nessun costo con periodo riconosciuto.",
    ) -> None:
        """Aggiorna il grafico costi occupando tutto lo spazio disponibile."""
        if not serie.disponibile:
            self.pulisci(messaggio_vuoto)
            return

        self.toolbar.setEnabled(True)
        self.lbl_vuoto.hide()
        self.canvas.imposta_opzioni(self._tipo_grafico, self._mostra_media)
        self.canvas.aggiorna_serie(serie)
        self.canvas.show()

        parti: list[str] = []
        if serie.media is not None:
            parti.append(
                f"Media: {formatta_euro(serie.media, decimali=serie.decimali, suffisso=serie.suffisso_unita)}"
            )
        if serie.totale is not None:
            parti.append(f"Totale: {formatta_euro(serie.totale, decimali=serie.decimali)}")
        if parti:
            self.lbl_riepilogo.setText("  •  ".join(parti))
            self.lbl_riepilogo.show()
        else:
            self.lbl_riepilogo.hide()

    def _on_cambia_tipo(self) -> None:
        nuovo_tipo: TipoGraficoCosti = "linea" if self.btn_linea.isChecked() else "barre"
        if nuovo_tipo == self._tipo_grafico:
            return
        self._tipo_grafico = nuovo_tipo
        if self.canvas.isVisible():
            self.canvas.imposta_opzioni(self._tipo_grafico, self._mostra_media)

    def _on_toggle_media(self, attivo: bool) -> None:
        self._mostra_media = attivo
        if self.canvas.isVisible():
            self.canvas.imposta_opzioni(self._tipo_grafico, self._mostra_media)
