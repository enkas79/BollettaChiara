"""Scheda Acqua (ATS): tabella ordinabile, KPI, grafici temizzati ed export PDF.

Parsing in bollettachiara.parser, esecuzione su QThreadPool via
bollettachiara.lavoratori, presentazione qui.
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QFileDialog,
    QMessageBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import parser
from .common import esporta_pdf_riepilogo, formatta_valore
from .grafico_consumi import VistaGraficoConsumi, formatta_valore_consumo, prepara_serie_consumo
from .grafico_costi import VistaGraficoCosti, formatta_euro, prepara_serie_costi
from .percorsi import destinazione_portatile
from .statistiche import riepiloga_acqua
from .tema import TemaPalette
from .widget_comuni import KpiCard, NumericTableItem, SchedaBase


class AcquaTab(SchedaBase):
    """Scheda di analisi per bollette Acqua in formato ATS."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            tipo_utenza="acqua",
            titolo_empty="Analisi Bollette Acqua (ATS)",
            sottotitolo_empty=(
                "Trascina qui uno o più PDF ATS delle tue bollette idriche,\n"
                "oppure seleziona i file dal computer per calcolare consumi medi e proiezione annua."
            ),
            etichetta_carica="Carica PDF ATS…",
            titolo_dialogo_file="Seleziona Bollette Acqua ATS",
            titolo_sidebar="RIEPILOGO ACQUA",
            parent=parent,
        )
        self.dati_acqua: list[parser.BollettaAcqua] = []

        colonne = [
            "Periodo",
            "Giorni",
            "Importo",
            "Consumo (mc)",
            "Costo/Giorno",
            "Media (mc/gg)",
            "File",
        ]
        self.configura_colonne_tabella(colonne)

        self._setup_sidebar()
        self._setup_grafici()
        self.applica_tema(self._palette)

    def _setup_sidebar(self) -> None:
        self.aggiungi_sezione_sidebar("Totali e consumi")
        self.card_totale_euro = self.aggiungi_card_sidebar(KpiCard("Totale Speso", "—", accent="water"))
        self.card_totale_mc = self.aggiungi_card_sidebar(KpiCard("Totale Metri Cubi", "—", accent="success"))

        self.aggiungi_sezione_sidebar("Indicatori e stime")
        self.card_costo_unitario = self.aggiungi_card_sidebar(KpiCard("Costo Medio Unitario", "—", accent="info"))
        self.card_stima_anno = self.aggiungi_card_sidebar(KpiCard("Proiezione Annua", "—", accent="brand"))
        self.finalizza_sidebar()

    def _setup_grafici(self) -> None:
        layout_costi = QVBoxLayout(self.tab_costi)
        layout_costi.setContentsMargins(0, 0, 0, 0)
        self.vista_costi = VistaGraficoCosti(
            colore_principale_chiave="water",
            etichetta_media="Mostra media",
            parent=self.tab_costi,
        )
        self.grafico_costi = self.vista_costi.canvas
        layout_costi.addWidget(self.vista_costi)

        layout_consumi = QVBoxLayout(self.tab_consumi)
        layout_consumi.setContentsMargins(0, 0, 0, 0)
        self.vista_consumi = VistaGraficoConsumi(("mc",), self.tab_consumi)
        self.vista_consumi.chk_media.setText("Mostra media")
        self.grafico_consumi = self.vista_consumi.canvases["mc"]
        layout_consumi.addWidget(self.vista_consumi)

    def _aggiorna_tema_contenuti(self, palette: TemaPalette) -> None:
        self.vista_costi.applica_tema(palette)
        self.vista_consumi.applica_tema(palette)
        if self.dati_acqua:
            self.aggiorna_interfaccia()
            self._applica_filtri_tabella()

    def reset_tutto(self) -> None:
        self.dati_acqua = []
        self.card_totale_euro.imposta_valore("—")
        self.card_totale_mc.imposta_valore("—")
        self.card_stima_anno.imposta_valore("—")
        self.card_costo_unitario.imposta_valore("—")
        self._aggiorna_grafici([])
        super().reset_tutto()

    def _elabora_risultati(self, records: list[Any], saltati: list[str], annullato: bool) -> None:
        typed_records: list[parser.BollettaAcqua] = list(records)
        self.dati_acqua = sorted(typed_records, key=lambda x: x.data_fine)
        self.aggiorna_interfaccia()
        self._mostra_avvisi(saltati, annullato)

    def _su_filtri_cambiati(self, indici_visibili: list[int]) -> None:
        if not self.dati_acqua:
            self.vista_costi.pulisci()
            self.vista_consumi.pulisci()
            return
        filtrati = [self.dati_acqua[i] for i in indici_visibili if 0 <= i < len(self.dati_acqua)]
        filtro_attivo = bool(self.txt_filtro.text().strip() or self.chk_solo_avvisi.isChecked())
        msg_costi = (
            "Nessun costo corrispondente ai filtri attivi."
            if filtro_attivo
            else "Nessun costo con periodo riconosciuto."
        )
        msg_consumi = (
            "Nessun consumo corrispondente ai filtri attivi."
            if filtro_attivo
            else "Nessun consumo con periodo riconosciuto."
        )
        self._aggiorna_grafico_costi(filtrati, messaggio_vuoto=msg_costi)
        self._aggiorna_grafico_consumi(filtrati, messaggio_vuoto=msg_consumi)

    def _mostra_avvisi(self, saltati: list[str], annullato: bool) -> None:
        dettagli: list[str] = []
        if saltati:
            dettagli.append("File saltati:")
            dettagli.extend(f"• {s}" for s in saltati)
        con_avvisi = [r for r in self.dati_acqua if r.avvisi]
        if con_avvisi:
            if dettagli:
                dettagli.append("")
            dettagli.append("Bollette con dati parziali:")
            for r in con_avvisi:
                dettagli.append(f"• {r.file}: " + "; ".join(r.avvisi))

        if not dettagli and not annullato:
            self.banner_avvisi.nascondi()
            return

        parti_titolo: list[str] = []
        if annullato:
            parti_titolo.append("Analisi interrotta dall'utente")
        if saltati:
            parti_titolo.append(f"{len(saltati)} file saltati")
        if con_avvisi:
            parti_titolo.append(f"{len(con_avvisi)} bollette con dati parziali")
        self.banner_avvisi.mostra_avvisi(" • ".join(parti_titolo), dettagli)

    def esporta_riepilogo_pdf(self) -> None:
        if not self.dati_acqua:
            QMessageBox.warning(self, "Attenzione", "Nessun dato da esportare.")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Salva Riepilogo ATS",
            destinazione_portatile("Riepilogo_Acqua_ATS.pdf"),
            "PDF Files (*.pdf)",
        )
        if not file_path:
            return

        sezioni = [
            (
                "TOTALI E CONSUMI",
                [
                    ("Numero Bollette", str(len(self.dati_acqua)), None),
                    ("Totale Spesa", self.card_totale_euro.lbl_valore.text(), "#2980B9"),
                    ("Totale Metri Cubi", self.card_totale_mc.lbl_valore.text(), "#16A085"),
                ],
            ),
            (
                "INDICATORI E STIME",
                [
                    ("Costo Medio Unitario", self.card_costo_unitario.lbl_valore.text(), None),
                    ("Proiezione Annua", self.card_stima_anno.lbl_valore.text(), "#E67E22"),
                ],
            ),
        ]

        try:
            esporta_pdf_riepilogo(
                file_path,
                "Report Analisi ACQUA",
                sezioni,
                colore_principale="#2980B9",
                footer_text="Documento generato da BollettaChiara",
            )
            self.stato_cambiato.emit(f"Report esportato in {file_path}")
            QMessageBox.information(self, "Successo", f"PDF salvato correttamente:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Errore ReportLab", f"Errore:\n{e}")

    def aggiorna_interfaccia(self) -> None:
        """Popola tabella, card KPI e grafici con i record correnti."""
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)

        colore_avviso = QColor(self._palette.warning)
        font_grassetto = QFont()
        font_grassetto.setBold(True)

        for idx, d in enumerate(self.dati_acqua):
            row = self.table.rowCount()
            self.table.insertRow(row)

            testo_periodo = f"⚠ {d.periodo}" if d.avvisi else d.periodo
            item_periodo = NumericTableItem(
                testo_periodo,
                d.data_fine.toordinal(),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            )
            item_periodo.setData(Qt.ItemDataRole.UserRole + 1, bool(d.avvisi))
            item_periodo.setData(Qt.ItemDataRole.UserRole + 2, idx)
            if d.avvisi:
                item_periodo.setForeground(colore_avviso)
                item_periodo.setToolTip("; ".join(d.avvisi))
            self.table.setItem(row, 0, item_periodo)

            self.table.setItem(
                row,
                1,
                NumericTableItem(str(d.giorni) if d.giorni > 0 else "—", d.giorni if d.giorni > 0 else None),
            )

            chiave_imp = float(d.importo) if d.importo is not None else None
            item_eur = NumericTableItem(formatta_valore(d.importo, "€ {:.2f}"), chiave_imp)
            item_eur.setFont(font_grassetto)
            self.table.setItem(row, 2, item_eur)

            chiave_mc = float(d.mc) if d.mc is not None else None
            self.table.setItem(row, 3, NumericTableItem(formatta_valore(d.mc, "{:f} mc"), chiave_mc))

            chiave_cd = float(d.costo_die) if d.costo_die is not None else None
            self.table.setItem(row, 4, NumericTableItem(formatta_valore(d.costo_die, "€ {:.3f} /gg"), chiave_cd))

            chiave_md = float(d.mc_die) if d.mc_die is not None else None
            self.table.setItem(row, 5, NumericTableItem(formatta_valore(d.mc_die, "{:.3f} mc/gg"), chiave_md))

            item_file = QTableWidgetItem(d.file)
            item_file.setToolTip(d.file)
            self.table.setItem(row, 6, item_file)

        self.table.setSortingEnabled(True)

        riepilogo = riepiloga_acqua(self.dati_acqua)
        self.card_totale_euro.imposta_valore(formatta_valore(riepilogo.importo, "€ {:.2f}"))
        self.card_totale_mc.imposta_valore(formatta_valore(riepilogo.consumo, "{:f} mc"))
        self.card_costo_unitario.imposta_valore(formatta_valore(riepilogo.prezzo_unitario, "€ {:.3f} / mc"))
        self.card_stima_anno.imposta_valore(formatta_valore(riepilogo.proiezione_annua, "€ {:.2f}"))

        self._aggiorna_grafici(self.dati_acqua)

    def _aggiorna_grafici(self, dati: list[parser.BollettaAcqua]) -> None:
        self._aggiorna_grafico_costi(dati)
        self._aggiorna_grafico_consumi(dati)

    def _aggiorna_grafico_costi(
        self,
        dati: list[parser.BollettaAcqua],
        messaggio_vuoto: str = "Nessun costo con periodo riconosciuto.",
    ) -> None:
        dati_grafico = [d for d in dati if d.giorni > 0]
        etichette = [d.periodo for d in dati_grafico]
        valori = [d.costo_die for d in dati_grafico]

        dettagli_per_punto: list[list[str]] = []
        for d in dati_grafico:
            dettagli: list[str] = []
            if d.importo is not None:
                dettagli.append(f"Totale bolletta: {formatta_euro(float(d.importo))} ({d.giorni} gg)")
            if d.mc is not None:
                dettagli.append(f"Consumo: {formatta_valore_consumo(float(d.mc), 'm³')}")
            dettagli_per_punto.append(dettagli)

        serie = prepara_serie_costi(
            etichette=etichette,
            valori=valori,
            titolo="Costo Reale Giornaliero (€ al giorno)",
            etichetta_asse_y="Costo giornaliero (€/gg)",
            suffisso_unita=" /gg",
            decimali=3,
            dettagli_per_punto=dettagli_per_punto,
            calcola_totale=False,
        )
        self.vista_costi.aggiorna_serie(serie, messaggio_vuoto=messaggio_vuoto)

    def _aggiorna_grafico_consumi(
        self,
        dati: list[parser.BollettaAcqua],
        messaggio_vuoto: str = "Nessun consumo con periodo riconosciuto.",
    ) -> None:
        dati_grafico = [d for d in dati if d.giorni > 0]
        etichette = [d.periodo for d in dati_grafico]
        valori = [d.mc for d in dati_grafico]
        serie = prepara_serie_consumo(
            etichette=etichette,
            valori=valori,
            unita="m³",
            titolo="Volume Consumato per periodo (m³)",
            etichetta_asse_y="Consumo (m³)",
        )
        self.vista_consumi.aggiorna_serie({"mc": serie}, messaggio_vuoto=messaggio_vuoto)
