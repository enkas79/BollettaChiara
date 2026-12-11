"""Utilità condivise tra le schede Energia (Luce/Gas) e Acqua.

Contiene l'estrazione testo PDF, il canvas Matplotlib temizzato e l'export
PDF di riepilogo multi-pagina.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

import matplotlib
import pdfplumber

matplotlib.use("QtAgg")
from matplotlib.axes import Axes
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PyQt6.QtWidgets import QSizePolicy, QWidget

from .tema import TEMA_CHIARO, TemaPalette

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas as pdf_canvas

    REPORTLAB_OK = True
except ImportError:
    REPORTLAB_OK = False

log = logging.getLogger(__name__)

RigaReport = tuple[str, str, str | None]
SezioneReport = tuple[str, Sequence[RigaReport]]


def formatta_valore(valore: Decimal | None, formato: str) -> str:
    """Mostra un valore assente con un trattino, conservando gli zeri."""
    return formato.format(valore) if valore is not None else "—"


def estrai_testo(path: str | Path, max_pagine: int = 2) -> str:
    """Estrae il testo delle prime `max_pagine` pagine di un PDF.

    Solleva eccezioni in caso di file illeggibile: il chiamante (worker
    su thread separato) le intercetta e le riporta all'utente.
    """
    percorso = Path(path)
    full_text = ""
    with pdfplumber.open(str(percorso)) as pdf:
        for i, page in enumerate(pdf.pages):
            if i >= max_pagine:
                break
            full_text += (page.extract_text() or "") + "\n"
    return full_text


class MplCanvas(FigureCanvasQTAgg):
    """Canvas Matplotlib condiviso e sincronizzato con la palette attiva."""

    def __init__(
        self,
        parent: QWidget | None = None,
        width: float = 5.0,
        height: float = 4.0,
        dpi: int = 100,
    ) -> None:
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.axes: Axes = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setParent(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(240)
        self._palette: TemaPalette = TEMA_CHIARO
        self.applica_tema(TEMA_CHIARO, ridisegna=False)

    def applica_tema(self, palette: TemaPalette, ridisegna: bool = True) -> None:
        """Allinea sfondo, assi, tacche, testi e bordi del grafico al tema corrente."""
        self._palette = palette
        self.fig.set_facecolor(palette.bg_surface)
        self.axes.set_facecolor(palette.bg_surface)
        self.axes.tick_params(colors=palette.text_secondary, which="both")
        self.axes.xaxis.label.set_color(palette.text_secondary)
        self.axes.yaxis.label.set_color(palette.text_secondary)
        self.axes.title.set_color(palette.text_primary)
        for lato in ("top", "right"):
            self.axes.spines[lato].set_visible(False)
        for lato in ("bottom", "left"):
            self.axes.spines[lato].set_color(palette.border_strong)
        if ridisegna:
            self.fig.tight_layout(pad=2.0)
            self.draw_idle()

    def prepara_grafico(self, titolo: str) -> Axes:
        """Pulisce gli assi e riapplica lo stile del tema prima di un nuovo tracciamento."""
        self.axes.clear()
        self.applica_tema(self._palette, ridisegna=False)
        self.axes.set_title(
            titolo,
            fontsize=13,
            fontweight="bold",
            color=self._palette.text_primary,
            pad=12,
        )
        return self.axes


def esporta_pdf_riepilogo(
    file_path: str | Path,
    titolo_report: str,
    sezioni: Sequence[SezioneReport],
    colore_principale: str = "#2E86C1",
    footer_text: str = "Documento generato da BollettaChiara",
) -> None:
    """Genera un PDF di riepilogo A4 con header colorato e sezioni a righe.

    `sezioni` è una sequenza di tuple (nome_sezione, righe) dove righe è una
    sequenza di tuple (etichetta, valore, colore_valore_hex_o_None).
    Se il contenuto supera una pagina, continua su pagine aggiuntive
    ripetendo header e footer.
    """
    if not REPORTLAB_OK:
        raise RuntimeError("Libreria 'reportlab' mancante. Esegui 'pip install reportlab'.")

    c = pdf_canvas.Canvas(str(file_path), pagesize=A4)
    width, height = A4
    margine_inf = 70

    def nuova_pagina() -> None:
        c.setStrokeColor(colors.HexColor(colore_principale))
        c.setLineWidth(2)
        c.line(50, height - 50, width - 50, height - 50)
        c.setFont("Helvetica-Bold", 24)
        c.setFillColor(colors.HexColor(colore_principale))
        c.drawCentredString(width / 2, height - 90, titolo_report)
        c.setFont("Helvetica", 10)
        c.setFillColor(colors.black)
        c.drawCentredString(width / 2, height - 110, f"Generato il: {date.today().strftime('%d/%m/%Y')}")
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.gray)
        c.drawCentredString(width / 2, 50, footer_text)

    def disegna_riga(y: float, etichetta: str, valore: str, colore_valore: colors.Color = colors.black) -> float:
        if y < margine_inf:
            c.showPage()
            nuova_pagina()
            y = height - 160
        c.setFillColor(colors.whitesmoke)
        c.rect(50, y - 5, width - 100, 30, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(colors.darkslategray)
        c.drawString(70, y + 5, etichetta)
        c.setFont("Helvetica-Bold", 14)
        c.setFillColor(colore_valore)
        c.drawRightString(width - 70, y + 5, str(valore))
        return y - 40

    nuova_pagina()
    y_pos: float = height - 160
    for nome_sezione, righe in sezioni:
        if y_pos - 60 < margine_inf:
            c.showPage()
            nuova_pagina()
            y_pos = height - 160
        c.setFillColor(colors.HexColor(colore_principale))
        c.rect(50, y_pos, width - 100, 25, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(60, y_pos + 7, nome_sezione)
        y_pos -= 40

        for etichetta, valore, colore_hex in righe:
            colore = colors.HexColor(colore_hex) if colore_hex else colors.black
            y_pos = disegna_riga(y_pos, etichetta, valore, colore)

        y_pos -= 20

    c.save()
