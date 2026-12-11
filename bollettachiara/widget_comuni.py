"""Componenti grafici condivisi e scheletro base delle schede BollettaChiara.

Autore: Enrico Martini
Versione modulo: 0.0.1 (la versione applicativa resta in version.txt)
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .lavoratori import TipoUtenza, WorkerParsingBase, avvia_worker, crea_worker_parsing
from .tema import TEMA_CHIARO, TemaPalette, icona_svg

__author__ = "Enrico Martini"


def _estrai_pdf_da_mime(event: QDragEnterEvent | QDropEvent) -> list[str]:
    mime = event.mimeData()
    if mime is None or not mime.hasUrls():
        return []
    risultati: list[str] = []
    for url in mime.urls():
        if url.isLocalFile():
            percorso = Path(url.toLocalFile())
            if percorso.is_file() and percorso.suffix.lower() == ".pdf":
                risultati.append(str(percorso))
    return risultati


class NumericTableItem(QTableWidgetItem):
    """Cella di tabella ordinabile su chiave numerica/temporale invece che testuale."""

    def __init__(
        self,
        testo: str,
        chiave_ordine: float | int | None,
        allineamento: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
    ) -> None:
        super().__init__(testo)
        self.setData(Qt.ItemDataRole.UserRole, chiave_ordine)
        self.setTextAlignment(allineamento)

    def __lt__(self, other: QTableWidgetItem) -> bool:
        v_self = self.data(Qt.ItemDataRole.UserRole)
        v_other = other.data(Qt.ItemDataRole.UserRole)
        if v_self is None and v_other is None:
            return self.text() < other.text()
        if v_self is None:
            return False
        if v_other is None:
            return True
        if isinstance(v_self, (int, float)) and isinstance(v_other, (int, float)):
            return v_self < v_other
        return str(v_self) < str(v_other)


class KpiCard(QFrame):
    """Card statistica unificata per la sidebar dei riepiloghi."""

    def __init__(
        self,
        titolo: str,
        valore_iniziale: str = "—",
        accent: str = "neutral",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("KpiCard")

        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(12)

        accent_bar = QFrame(self)
        accent_bar.setObjectName("KpiAccentBar")
        accent_bar.setProperty("accent", accent)
        accent_bar.setFixedWidth(4)
        outer.addWidget(accent_bar)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.lbl_titolo = QLabel(titolo.upper())
        self.lbl_titolo.setObjectName("KpiTitle")
        layout.addWidget(self.lbl_titolo)

        self.lbl_valore = QLabel(valore_iniziale)
        self.lbl_valore.setObjectName("KpiValue")
        self.lbl_valore.setProperty("accent", accent)
        self.lbl_valore.setWordWrap(True)
        self.lbl_valore.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.lbl_valore)

        self.lbl_hint = QLabel("")
        self.lbl_hint.setObjectName("KpiHint")
        self.lbl_hint.setWordWrap(True)
        self.lbl_hint.hide()
        layout.addWidget(self.lbl_hint)

        outer.addLayout(layout, stretch=1)

    def imposta_valore(self, testo: str, hint: str | None = None) -> None:
        """Aggiorna il valore visualizzato ed eventualmente una nota secondaria."""
        self.lbl_valore.setText(testo)
        if hint:
            self.lbl_hint.setText(hint)
            self.lbl_hint.show()
        else:
            self.lbl_hint.hide()


class DropZoneEmptyState(QFrame):
    """Stato iniziale guidato con area Drag & Drop per file PDF."""

    file_rilasciati = pyqtSignal(list)
    carica_richiesto = pyqtSignal()

    def __init__(self, titolo: str, sottotitolo: str, testo_pulsante: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setProperty("dragActive", False)
        self.setAcceptDrops(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_icona = QLabel()
        self.lbl_icona.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_icona)

        self.lbl_titolo = QLabel(titolo)
        self.lbl_titolo.setObjectName("EmptyTitle")
        self.lbl_titolo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_titolo)

        self.lbl_sottotitolo = QLabel(sottotitolo)
        self.lbl_sottotitolo.setObjectName("EmptySubtitle")
        self.lbl_sottotitolo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_sottotitolo.setWordWrap(True)
        layout.addWidget(self.lbl_sottotitolo)

        layout.addSpacing(8)

        self.btn_azione = QPushButton(testo_pulsante)
        self.btn_azione.setProperty("variant", "primary")
        self.btn_azione.setIconSize(QSize(18, 18))
        self.btn_azione.clicked.connect(self.carica_richiesto.emit)
        layout.addWidget(self.btn_azione, alignment=Qt.AlignmentFlag.AlignCenter)

    def applica_tema(self, palette: TemaPalette) -> None:
        """Aggiorna icona e contrasto sul tema corrente."""
        ico = icona_svg("upload", palette.accent, 40)
        self.lbl_icona.setPixmap(ico.pixmap(40, 40))
        self.btn_azione.setIcon(icona_svg("upload", palette.accent_text, 18))

    def _imposta_drag(self, attivo: bool) -> None:
        if self.property("dragActive") != attivo:
            self.setProperty("dragActive", attivo)
            stile = self.style()
            if stile is not None:
                stile.unpolish(self)
                stile.polish(self)

    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        if event is not None and _estrai_pdf_da_mime(event):
            self._imposta_drag(True)
            event.acceptProposedAction()
        elif event is not None:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent | None) -> None:
        self._imposta_drag(False)
        if event is not None:
            event.accept()

    def dropEvent(self, event: QDropEvent | None) -> None:
        self._imposta_drag(False)
        if event is None:
            return
        files = _estrai_pdf_da_mime(event)
        if files:
            event.acceptProposedAction()
            self.file_rilasciati.emit(files)
        else:
            event.ignore()


class BannerAvvisi(QFrame):
    """Banner non bloccante per segnalare file saltati e bollette con dati parziali."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BannerAvvisi")
        self._espanso = False
        self.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        riga_top = QHBoxLayout()
        riga_top.setSpacing(8)

        self.lbl_icona = QLabel()
        riga_top.addWidget(self.lbl_icona)

        self.lbl_titolo = QLabel()
        self.lbl_titolo.setObjectName("BannerTitle")
        self.lbl_titolo.setWordWrap(True)
        riga_top.addWidget(self.lbl_titolo, stretch=1)

        self.btn_dettagli = QPushButton("Mostra dettagli")
        self.btn_dettagli.setProperty("variant", "ghost")
        self.btn_dettagli.clicked.connect(self._toggle_dettagli)
        riga_top.addWidget(self.btn_dettagli)

        self.btn_chiudi = QPushButton("Chiudi")
        self.btn_chiudi.setProperty("variant", "ghost")
        self.btn_chiudi.clicked.connect(self.nascondi)
        riga_top.addWidget(self.btn_chiudi)

        layout.addLayout(riga_top)

        self.scroll_dettagli = QScrollArea()
        self.scroll_dettagli.setWidgetResizable(True)
        self.scroll_dettagli.setMaximumHeight(120)
        self.scroll_dettagli.hide()

        self.lbl_dettagli = QLabel()
        self.lbl_dettagli.setObjectName("BannerDetail")
        self.lbl_dettagli.setWordWrap(True)
        self.lbl_dettagli.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.scroll_dettagli.setWidget(self.lbl_dettagli)

        layout.addWidget(self.scroll_dettagli)

    def applica_tema(self, palette: TemaPalette) -> None:
        """Aggiorna l'icona di avviso in base al tema."""
        self.lbl_icona.setPixmap(icona_svg("avviso", palette.warning, 18).pixmap(18, 18))

    def mostra_avvisi(self, titolo: str, dettagli: Sequence[str]) -> None:
        """Mostra il banner con un riepilogo sintetico e i dettagli opzionali."""
        self.lbl_titolo.setText(titolo)
        self.lbl_dettagli.setText("\n".join(dettagli))
        has_dettagli = bool(dettagli)
        self.btn_dettagli.setVisible(has_dettagli)
        self._espanso = False
        self.scroll_dettagli.hide()
        self.btn_dettagli.setText("Mostra dettagli")
        self.show()

    def nascondi(self) -> None:
        """Nasconde e svuota il banner."""
        self._espanso = False
        self.scroll_dettagli.hide()
        self.hide()

    def _toggle_dettagli(self) -> None:
        self._espanso = not self._espanso
        self.scroll_dettagli.setVisible(self._espanso)
        self.btn_dettagli.setText("Nascondi dettagli" if self._espanso else "Mostra dettagli")


class BarraProgressoInline(QFrame):
    """Indicatore di avanzamento non bloccante con pulsante di annullamento reale."""

    annulla_richiesto = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BarraProgresso")
        self.hide()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        self.lbl_stato = QLabel("Analisi in corso…")
        layout.addWidget(self.lbl_stato, stretch=1)

        self.progress = QProgressBar()
        self.progress.setMinimumWidth(220)
        self.progress.setMaximumWidth(320)
        layout.addWidget(self.progress)

        self.btn_annulla = QPushButton("Annulla")
        self.btn_annulla.setProperty("variant", "ghost-danger")
        self.btn_annulla.clicked.connect(self._on_annulla)
        layout.addWidget(self.btn_annulla)

    def avvia(self, totale: int) -> None:
        """Mostra la barra all'inizio di un'elaborazione."""
        self.progress.setRange(0, max(1, totale))
        self.progress.setValue(0)
        self.lbl_stato.setText("Avvio analisi PDF…")
        self.btn_annulla.setEnabled(True)
        self.show()

    def aggiorna(self, attuale: int, totale: int, nome_file: str) -> None:
        """Aggiorna testo e avanzamento."""
        self.progress.setMaximum(max(1, totale))
        self.progress.setValue(attuale)
        self.lbl_stato.setText(f"Analisi di {nome_file} ({attuale}/{totale})")

    def _on_annulla(self) -> None:
        self.btn_annulla.setEnabled(False)
        self.lbl_stato.setText("Annullamento in corso…")
        self.annulla_richiesto.emit()


class SchedaBase(QWidget):
    """Scheletro condiviso per le schede di analisi (Luce/Gas e Acqua)."""

    stato_cambiato = pyqtSignal(str)

    def __init__(
        self,
        tipo_utenza: TipoUtenza,
        titolo_empty: str,
        sottotitolo_empty: str,
        etichetta_carica: str,
        titolo_dialogo_file: str,
        titolo_sidebar: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._tipo_utenza: TipoUtenza = tipo_utenza
        self._titolo_dialogo_file = titolo_dialogo_file
        self._palette: TemaPalette = TEMA_CHIARO
        self._worker_corrente: WorkerParsingBase | None = None
        self.setAcceptDrops(True)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(12)

        # Barra superiore azioni e filtri
        action_bar = QFrame()
        action_bar.setObjectName("TabActionBar")
        bar_layout = QHBoxLayout(action_bar)
        bar_layout.setContentsMargins(12, 8, 12, 8)
        bar_layout.setSpacing(8)

        self.txt_filtro = QLineEdit()
        self.txt_filtro.setPlaceholderText("Filtra per periodo, importo o file…")
        self.txt_filtro.setClearButtonEnabled(True)
        self.txt_filtro.setMinimumWidth(160)
        self.txt_filtro.setMaximumWidth(280)
        self.txt_filtro.textChanged.connect(self._applica_filtri_tabella)
        bar_layout.addWidget(self.txt_filtro)

        self.chk_solo_avvisi = QCheckBox("Solo avvisi")
        self.chk_solo_avvisi.toggled.connect(self._applica_filtri_tabella)
        bar_layout.addWidget(self.chk_solo_avvisi)

        self.lbl_conteggio = QLabel("0 voci")
        self.lbl_conteggio.setObjectName("CountBadge")
        bar_layout.addWidget(self.lbl_conteggio)

        bar_layout.addStretch()

        self.btn_load = QPushButton(etichetta_carica)
        self.btn_load.setProperty("variant", "primary")
        self.btn_load.setIconSize(QSize(16, 16))
        self.btn_load.clicked.connect(self.scegli_e_carica_pdf)
        bar_layout.addWidget(self.btn_load)

        self.btn_print = QPushButton("Salva Riepilogo PDF")
        self.btn_print.setProperty("variant", "secondary")
        self.btn_print.setIconSize(QSize(16, 16))
        self.btn_print.setEnabled(False)
        self.btn_print.clicked.connect(self.esporta_riepilogo_pdf)
        bar_layout.addWidget(self.btn_print)

        self.btn_reset = QPushButton("Reset")
        self.btn_reset.setProperty("variant", "ghost-danger")
        self.btn_reset.setIconSize(QSize(16, 16))
        self.btn_reset.setEnabled(False)
        self.btn_reset.clicked.connect(self.reset_tutto)
        bar_layout.addWidget(self.btn_reset)

        root_layout.addWidget(action_bar)

        self.barra_progresso = BarraProgressoInline(self)
        self.barra_progresso.annulla_richiesto.connect(self._annulla_parsing)
        root_layout.addWidget(self.barra_progresso)

        self.banner_avvisi = BannerAvvisi(self)
        root_layout.addWidget(self.banner_avvisi)

        # Area principale: Empty State (0) <-> Workspace Splitter (1)
        self.stack = QStackedWidget()
        root_layout.addWidget(self.stack, stretch=1)

        self.empty_state = DropZoneEmptyState(titolo_empty, sottotitolo_empty, etichetta_carica, self)
        self.empty_state.carica_richiesto.connect(self.scegli_e_carica_pdf)
        self.empty_state.file_rilasciati.connect(self.carica_files)
        self.stack.addWidget(self.empty_state)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("WorkspaceTabs")

        self.tab_dati = QWidget()
        self.table = QTableWidget()
        self._configura_tabella()
        dati_layout = QVBoxLayout(self.tab_dati)
        dati_layout.setContentsMargins(0, 0, 0, 0)
        dati_layout.addWidget(self.table)
        self.tabs.addTab(self.tab_dati, "Tabella Dati")

        self.tab_costi = QWidget()
        self.tabs.addTab(self.tab_costi, "Grafico Costi")

        self.tab_consumi = QWidget()
        self.tabs.addTab(self.tab_consumi, "Grafico Consumi")

        self.splitter.addWidget(self.tabs)

        # Sidebar KPI dentro QScrollArea
        scroll_sidebar = QScrollArea()
        scroll_sidebar.setWidgetResizable(True)
        scroll_sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_sidebar.setMinimumWidth(290)
        scroll_sidebar.setMaximumWidth(380)

        self.stats_frame = QFrame()
        self.stats_frame.setObjectName("KpiSidebar")
        self.stats_layout = QVBoxLayout(self.stats_frame)
        self.stats_layout.setContentsMargins(12, 12, 12, 12)
        self.stats_layout.setSpacing(8)

        lbl_title = QLabel(titolo_sidebar)
        lbl_title.setObjectName("SectionLabel")
        self.stats_layout.addWidget(lbl_title)

        scroll_sidebar.setWidget(self.stats_frame)
        self.splitter.addWidget(scroll_sidebar)

        self.splitter.setStretchFactor(0, 7)
        self.splitter.setStretchFactor(1, 3)

        self.stack.addWidget(self.splitter)
        self.stack.setCurrentIndex(0)

    def _configura_tabella(self) -> None:
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        v_header = self.table.verticalHeader()
        if v_header is not None:
            v_header.setVisible(False)
            v_header.setDefaultSectionSize(34)

    def configura_colonne_tabella(self, colonne: Sequence[str]) -> None:
        """Imposta le intestazioni e il comportamento di ridimensionamento delle colonne."""
        self.table.setColumnCount(len(colonne))
        self.table.setHorizontalHeaderLabels(list(colonne))
        header = self.table.horizontalHeader()
        if header is not None:
            header.setMinimumSectionSize(80)
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            if len(colonne) > 0:
                header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            if len(colonne) > 1:
                header.setSectionResizeMode(len(colonne) - 1, QHeaderView.ResizeMode.Stretch)

    def aggiungi_sezione_sidebar(self, titolo: str) -> None:
        """Aggiunge un'intestazione di sezione alla sidebar KPI."""
        lbl = QLabel(titolo.upper())
        lbl.setObjectName("SectionLabel")
        self.stats_layout.addWidget(lbl)

    def aggiungi_card_sidebar(self, card: KpiCard) -> KpiCard:
        """Inserisce una KpiCard nella sidebar."""
        self.stats_layout.addWidget(card)
        return card

    def finalizza_sidebar(self) -> None:
        """Aggiunge lo stretch finale nella sidebar."""
        self.stats_layout.addStretch()

    def applica_tema(self, palette: TemaPalette) -> None:
        """Aggiorna icone SVG e canvas Matplotlib quando cambia il tema."""
        self._palette = palette
        self.empty_state.applica_tema(palette)
        self.banner_avvisi.applica_tema(palette)

        self.btn_load.setIcon(icona_svg("upload", palette.accent_text, 16))
        self.btn_print.setIcon(icona_svg("export", palette.text_primary, 16))
        self.btn_reset.setIcon(icona_svg("reset", palette.danger_text, 16))

        self.tabs.setTabIcon(0, icona_svg("tabella", palette.text_secondary, 16))
        self.tabs.setTabIcon(1, icona_svg("costi", palette.text_secondary, 16))
        self.tabs.setTabIcon(2, icona_svg("consumi", palette.text_secondary, 16))

        self._aggiorna_tema_contenuti(palette)

    def _aggiorna_tema_contenuti(self, palette: TemaPalette) -> None:
        """Hook per aggiornare i grafici/contenuti specifici della sottoclasse."""

    def scegli_e_carica_pdf(self) -> None:
        """Apre il selettore file multiplo e avvia il parsing."""
        files, _ = QFileDialog.getOpenFileNames(self, self._titolo_dialogo_file, "", "PDF Files (*.pdf)")
        if files:
            self.carica_files(files)

    def carica_files(self, files: Sequence[str]) -> None:
        """Avvia il worker di parsing sui file selezionati, collegando i segnali prima dello start."""
        percorsi = [f for f in files if f]
        if not percorsi or self._worker_corrente is not None:
            return

        self.reset_tutto()
        self._imposta_stato_elaborazione(True, len(percorsi))

        worker = crea_worker_parsing(self._tipo_utenza, percorsi)
        self._worker_corrente = worker
        worker.segnali.progresso.connect(self._on_progresso)
        worker.segnali.finito.connect(self._on_parsing_finito)
        avvia_worker(worker)

    def _imposta_stato_elaborazione(self, attivo: bool, totale: int = 0) -> None:
        self.btn_load.setEnabled(not attivo)
        self.txt_filtro.setEnabled(not attivo)
        self.chk_solo_avvisi.setEnabled(not attivo)
        if attivo:
            self.btn_print.setEnabled(False)
            self.btn_reset.setEnabled(False)
            self.barra_progresso.avvia(totale)
            self.stato_cambiato.emit(f"Analisi di {totale} file PDF in corso…")
        else:
            self.barra_progresso.hide()

    def _annulla_parsing(self) -> None:
        if self._worker_corrente is not None:
            self._worker_corrente.richiedi_annullamento()
            self.stato_cambiato.emit("Annullamento analisi richiesto…")

    def _on_progresso(self, attuale: int, totale: int, nome: str) -> None:
        self.barra_progresso.aggiorna(attuale, totale, nome)

    def _on_parsing_finito(self, records: list[Any], saltati: list[str], annullato: bool) -> None:
        self._worker_corrente = None
        self._imposta_stato_elaborazione(False)

        self._elabora_risultati(records, saltati, annullato)
        ha_dati = self.table.rowCount() > 0
        self.btn_print.setEnabled(ha_dati)
        self.btn_reset.setEnabled(ha_dati or bool(saltati))
        self.stack.setCurrentIndex(1 if ha_dati else 0)
        self._applica_filtri_tabella()

        if annullato:
            self.stato_cambiato.emit(f"Analisi annullata: {self.table.rowCount()} voci caricate.")
        else:
            self.stato_cambiato.emit(f"Caricamento completato: {self.table.rowCount()} voci analizzate.")

    def _elabora_risultati(self, records: list[Any], saltati: list[str], annullato: bool) -> None:
        """Implementato dalle sottoclassi per popolare tabella, KPI e grafici."""
        raise NotImplementedError

    def _riga_ha_avviso(self, row: int) -> bool:
        item = self.table.item(row, 0)
        return bool(item and item.data(Qt.ItemDataRole.UserRole + 1))

    def _indice_record_riga(self, row: int) -> int | None:
        item = self.table.item(row, 0)
        val = item.data(Qt.ItemDataRole.UserRole + 2) if item is not None else None
        return val if isinstance(val, int) else None

    def _su_filtri_cambiati(self, indici_visibili: list[int]) -> None:
        """Hook opzionale invocato quando cambiano le righe visibili in tabella."""

    def _applica_filtri_tabella(self) -> None:
        testo = self.txt_filtro.text().strip().lower()
        solo_avvisi = self.chk_solo_avvisi.isChecked()
        totale = self.table.rowCount()
        visibili = 0
        indici_visibili: list[int] = []

        for row in range(totale):
            match_testo = True
            if testo:
                match_testo = any(
                    testo in (self.table.item(row, col).text().lower() if self.table.item(row, col) else "")
                    for col in range(self.table.columnCount())
                )
            match_avviso = (not solo_avvisi) or self._riga_ha_avviso(row)
            mostra = match_testo and match_avviso
            self.table.setRowHidden(row, not mostra)
            if mostra:
                visibili += 1
                idx = self._indice_record_riga(row)
                if idx is not None:
                    indici_visibili.append(idx)

        if totale == 0:
            self.lbl_conteggio.setText("0 voci")
        elif visibili == totale:
            self.lbl_conteggio.setText(f"{totale} {'voce' if totale == 1 else 'voci'}")
        else:
            self.lbl_conteggio.setText(f"{visibili}/{totale} voci")

        self._su_filtri_cambiati(indici_visibili)

    def reset_tutto(self) -> None:
        """Svuota i dati della scheda e torna all'empty state."""
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.table.setSortingEnabled(True)
        self.txt_filtro.clear()
        self.chk_solo_avvisi.setChecked(False)
        self.banner_avvisi.nascondi()
        self.btn_print.setEnabled(False)
        self.btn_reset.setEnabled(False)
        self.stack.setCurrentIndex(0)
        self._applica_filtri_tabella()
        self.stato_cambiato.emit("Scheda azzerata.")

    def esporta_riepilogo_pdf(self) -> None:
        """Esporta il riepilogo PDF della scheda corrente."""
        raise NotImplementedError

    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        if event is not None and _estrai_pdf_da_mime(event):
            event.acceptProposedAction()
        elif event is not None:
            event.ignore()

    def dropEvent(self, event: QDropEvent | None) -> None:
        if event is None:
            return
        files = _estrai_pdf_da_mime(event)
        if files:
            event.acceptProposedAction()
            self.carica_files(files)
        else:
            event.ignore()
