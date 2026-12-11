"""Dialoghi 'Informazioni' e 'Guida' del menu Aiuto."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QMessageBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .versioni import leggi_versione_locale

AUTORE = "Enrico Martini"


def mostra_informazioni(parent: QWidget | None) -> None:
    """Mostra il dialogo Informazioni con autore e versione da version.txt."""
    versione = leggi_versione_locale() or "sconosciuta"
    QMessageBox.about(
        parent,
        "Informazioni su BollettaChiara",
        f"<h3>BollettaChiara</h3>"
        f"<p><b>Versione:</b> {versione}<br>"
        f"<b>Autore:</b> {AUTORE}</p>"
        f"<p>Analizzatore di bollette Luce, Gas e Acqua da PDF, con tabella ordinabile, "
        f"grafici di andamento costi/consumi ed export riepilogo in PDF.</p>",
    )


def mostra_guida(parent: QWidget | None) -> None:
    """Mostra la guida all'uso in una finestra dedicata coerente col tema."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Guida all'uso — BollettaChiara")
    dialog.resize(560, 440)

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(12)

    browser = QTextBrowser(dialog)
    browser.setOpenExternalLinks(True)
    browser.setHtml(
        "<h2>Come usare BollettaChiara</h2>"
        "<ol>"
        "<li>Seleziona il tipo di utenza nell'intestazione (<b>Luce / Gas</b> o <b>Acqua</b>).</li>"
        "<li>Trascina i file PDF nell'area di lavoro oppure premi <b>Carica Bollette PDF…</b>.</li>"
        "<li>Usa la barra di filtro e <b>Solo avvisi</b> per individuare rapidamente voci o dati parziali; "
        "clicca sulle intestazioni per ordinare le colonne.</li>"
        "<li>Consulta i grafici nelle schede <b>Grafico Costi</b> e <b>Grafico Consumi</b> "
        "e i totali nella barra laterale.</li>"
        "<li>Premi <b>Salva Riepilogo PDF</b> per esportare un report riassuntivo.</li>"
        "<li>Usa <b>Visualizza → Tema</b> per alternare tema Sistema, Chiaro o Scuro ad alto contrasto.</li>"
        "</ol>"
        "<h3>Note sui dati</h3>"
        "<p>I dati vengono estratti dal testo selezionabile dei PDF: le bollette con campi mancanti "
        "sono segnalate con <b>⚠</b> in tabella e nel banner superiore. "
        "Il trattino <b>—</b> indica un campo assente, distinto dallo zero reale.</p>"
    )
    layout.addWidget(browser)

    bottoni = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=dialog)
    bottoni.rejected.connect(dialog.accept)
    bottoni.accepted.connect(dialog.accept)
    layout.addWidget(bottoni)

    dialog.exec()
