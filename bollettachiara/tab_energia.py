"""Scheda Luce/Gas: tabella ordinabile, KPI, grafici temizzati ed export PDF.

La logica di parsing vive in bollettachiara.parser (modulo puro testabile);
qui si orchestrano presentazione, worker su QThreadPool e grafici.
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
from .grafico_consumi import SerieConsumo, VistaGraficoConsumi, formatta_valore_consumo, prepara_serie_consumo
from .grafico_costi import VistaGraficoCosti, formatta_euro, prepara_serie_costi
from .percorsi import destinazione_portatile
from .statistiche import _GRUPPO_CONSUMO, raggruppa_mesi_energia, riepiloga_energia
from .tema import TemaPalette
from .widget_comuni import KpiCard, NumericTableItem, SchedaBase

_ETICHETTE_UNITA: dict[str, str] = {"kwh": "kWh", "smc": "Smc", "mc": "Smc"}


class EnergiaTab(SchedaBase):
    """Scheda di analisi per bollette Luce e Gas."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            tipo_utenza="energia",
            titolo_empty="Analisi Bollette Luce e Gas",
            sottotitolo_empty=(
                "Trascina qui uno o più PDF delle tue bollette luce o gas,\n"
                "oppure seleziona i file dal computer per estrarre costi, consumi e prezzi medi."
            ),
            etichetta_carica="Carica Bollette PDF…",
            titolo_dialogo_file="Seleziona Bollette Luce/Gas",
            titolo_sidebar="RIEPILOGO ANALISI",
            parent=parent,
        )
        self.dati_ordinati: list[parser.BollettaEnergia] = []
        self.tipo_bolletta: str = "Bollette"

        colonne = [
            "Mese",
            "Totale Lordo",
            "Canone RAI",
            "Netto (Energia)",
            "Consumo",
            "Prezzo Unit.",
            "File Origine",
        ]
        self.configura_colonne_tabella(colonne)
        self.table.setColumnHidden(2, True)

        self._setup_sidebar()
        self._setup_grafici()
        self.applica_tema(self._palette)

    def _setup_sidebar(self) -> None:
        self.aggiungi_sezione_sidebar("Totali cumulativi")
        self.card_netto = self.aggiungi_card_sidebar(KpiCard("Totale Netto", "—", accent="success"))
        self.card_consumi = self.aggiungi_card_sidebar(KpiCard("Totale Consumi", "—", accent="brand"))
        self.card_rai = self.aggiungi_card_sidebar(KpiCard("Canone RAI", "€ 0.00", accent="danger"))

        self.aggiungi_sezione_sidebar("Medie e indici")
        self.card_media = self.aggiungi_card_sidebar(KpiCard("Spesa media per voce", "—", accent="neutral"))
        self.card_prezzo = self.aggiungi_card_sidebar(KpiCard("Prezzo Medio Unitario", "—", accent="info"))
        self.finalizza_sidebar()

    def _setup_grafici(self) -> None:
        layout_costi = QVBoxLayout(self.tab_costi)
        layout_costi.setContentsMargins(0, 0, 0, 0)
        self.vista_costi = VistaGraficoCosti(
            colore_principale_chiave="energy",
            etichetta_media="Mostra media mensile",
            parent=self.tab_costi,
        )
        self.canvas_costi = self.vista_costi.canvas
        layout_costi.addWidget(self.vista_costi)

        tab_consumi_layout = QVBoxLayout(self.tab_consumi)
        tab_consumi_layout.setContentsMargins(0, 0, 0, 0)
        self.vista_consumi = VistaGraficoConsumi(("kwh", "smc"), self.tab_consumi)
        self.canvas_consumi = self.vista_consumi.canvases
        self.lbl_consumi_vuoti = self.vista_consumi.lbl_vuoto
        tab_consumi_layout.addWidget(self.vista_consumi)

    def _aggiorna_tema_contenuti(self, palette: TemaPalette) -> None:
        self.vista_costi.applica_tema(palette)
        self.vista_consumi.applica_tema(palette)
        if self.dati_ordinati:
            self._riempi_tabella(self.dati_ordinati)
            self._applica_filtri_tabella()

    def reset_tutto(self) -> None:
        self.dati_ordinati = []
        self.tipo_bolletta = "Bollette"
        self.table.setColumnHidden(2, True)
        self.card_netto.imposta_valore("—")
        self.card_consumi.imposta_valore("—")
        self.card_rai.imposta_valore("€ 0.00")
        self.card_media.imposta_valore("—")
        self.card_prezzo.imposta_valore("—")
        self.aggiorna_grafici([])
        super().reset_tutto()

    def _elabora_risultati(self, records: list[Any], saltati: list[str], annullato: bool) -> None:
        typed_records: list[parser.BollettaEnergia] = list(records)
        typed_records.sort(key=lambda r: (r.data_sort is None, r.data_sort or r.nome_file))
        self.dati_ordinati = typed_records
        self.tipo_bolletta = parser.classifica_tipo(typed_records)
        self._riempi_tabella(typed_records)
        self.aggiorna_grafici(typed_records)
        self._mostra_avvisi(typed_records, saltati, annullato)

    def _su_filtri_cambiati(self, indici_visibili: list[int]) -> None:
        if not self.dati_ordinati:
            self.vista_costi.pulisci()
            self.vista_consumi.pulisci()
            return
        filtrati = [self.dati_ordinati[i] for i in indici_visibili if 0 <= i < len(self.dati_ordinati)]
        filtro_attivo = bool(self.txt_filtro.text().strip() or self.chk_solo_avvisi.isChecked())
        msg_costi = (
            "Nessun costo corrispondente ai filtri attivi."
            if filtro_attivo
            else "Nessun costo con periodo riconosciuto."
        )
        msg_consumi = (
            "Nessun consumo corrispondente ai filtri attivi."
            if filtro_attivo
            else "Nessun consumo con periodo e unità riconosciuti."
        )
        self._aggiorna_grafico_costi(filtrati, messaggio_vuoto=msg_costi)
        self._aggiorna_grafico_consumi(filtrati, messaggio_vuoto=msg_consumi)

    def _riempi_tabella(self, records: list[parser.BollettaEnergia]) -> None:
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)

        colore_avviso = QColor(self._palette.warning)
        colore_rai = QColor(self._palette.danger_text)
        colore_prezzo = QColor(self._palette.accent)
        font_grassetto = QFont()
        font_grassetto.setBold(True)

        for idx, rec in enumerate(records):
            row = self.table.rowCount()
            self.table.insertRow(row)

            display = rec.display if rec.data_sort is not None else f"⚠ {rec.display}"
            chiave_data = rec.data_sort.toordinal() if rec.data_sort is not None else None
            item_mese = NumericTableItem(
                display,
                chiave_data,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            )
            item_mese.setData(Qt.ItemDataRole.UserRole + 1, rec.incerto)
            item_mese.setData(Qt.ItemDataRole.UserRole + 2, idx)
            if rec.incerto:
                item_mese.setForeground(colore_avviso)
                item_mese.setToolTip("; ".join(rec.avvisi) if rec.avvisi else "Dati parziali")
            self.table.setItem(row, 0, item_mese)

            chiave_lordo = float(rec.lordo) if rec.lordo is not None else None
            self.table.setItem(
                row,
                1,
                NumericTableItem(formatta_valore(rec.lordo, "€ {:.2f}"), chiave_lordo),
            )

            item_rai = NumericTableItem(f"€ {rec.rai:.2f}", float(rec.rai))
            if rec.rai != 0:
                item_rai.setForeground(colore_rai)
            self.table.setItem(row, 2, item_rai)

            chiave_netto = float(rec.netto) if rec.netto is not None else None
            item_netto = NumericTableItem(formatta_valore(rec.netto, "€ {:.2f}"), chiave_netto)
            item_netto.setFont(font_grassetto)
            self.table.setItem(row, 3, item_netto)

            unita = _ETICHETTE_UNITA.get(rec.unita, "?")
            consumo_str = formatta_valore(rec.consumo, "{:f}") + (f" {unita}" if rec.consumo is not None else "")
            chiave_cons = float(rec.consumo) if rec.consumo is not None else None
            item_cons = NumericTableItem(consumo_str, chiave_cons)
            if rec.consumo is None or rec.unita == "?":
                item_cons.setForeground(colore_avviso)
            self.table.setItem(row, 4, item_cons)

            p_unit = rec.netto / rec.consumo if rec.netto is not None and rec.consumo and rec.unita != "?" else None
            chiave_prz = float(p_unit) if p_unit is not None else None
            item_prz = NumericTableItem(formatta_valore(p_unit, f"€ {{:.3f}} / {unita}"), chiave_prz)
            item_prz.setForeground(colore_prezzo)
            self.table.setItem(row, 5, item_prz)

            item_file = QTableWidgetItem(rec.nome_file)
            item_file.setToolTip(rec.nome_file)
            self.table.setItem(row, 6, item_file)

        self.table.setColumnHidden(2, not any(r.rai != 0 for r in records))
        self.table.setSortingEnabled(True)

        riepilogo = riepiloga_energia(records)
        self.card_netto.imposta_valore(formatta_valore(riepilogo.netto, "€ {:.2f}"))
        self.card_rai.imposta_valore(f"€ {riepilogo.rai:.2f}")
        self.card_media.imposta_valore(formatta_valore(riepilogo.media_per_voce, "€ {:.2f}"))
        consumi = [
            f"{valore:f} {_ETICHETTE_UNITA[u]}" for u, valore in riepilogo.consumi.items() if valore is not None
        ]
        prezzi = [
            f"€ {valore:.3f} / {_ETICHETTE_UNITA[u]}"
            for u, valore in riepilogo.prezzi_unitari.items()
            if valore is not None
        ]
        self.card_consumi.imposta_valore("\n".join(consumi) or "—")
        self.card_prezzo.imposta_valore("\n".join(prezzi) or "—")

    def _mostra_avvisi(
        self,
        records: list[parser.BollettaEnergia],
        saltati: list[str],
        annullato: bool,
    ) -> None:
        dettagli: list[str] = []
        if saltati:
            dettagli.append("File saltati:")
            dettagli.extend(f"• {s}" for s in saltati)
        incerti = [r for r in records if r.incerto]
        if incerti:
            if dettagli:
                dettagli.append("")
            dettagli.append("Bollette con dati parziali:")
            for r in incerti:
                motivo = "; ".join(r.avvisi) if r.avvisi else "dati parziali"
                dettagli.append(f"• {r.nome_file} — {r.display}: {motivo}")

        if not dettagli and not annullato:
            self.banner_avvisi.nascondi()
            return

        parti_titolo: list[str] = []
        if annullato:
            parti_titolo.append("Analisi interrotta dall'utente")
        if saltati:
            parti_titolo.append(f"{len(saltati)} file saltati")
        if incerti:
            parti_titolo.append(f"{len(incerti)} bollette con dati parziali")
        self.banner_avvisi.mostra_avvisi(" • ".join(parti_titolo), dettagli)

    def esporta_riepilogo_pdf(self) -> None:
        if not self.dati_ordinati:
            QMessageBox.warning(self, "Attenzione", "Nessun dato da esportare.\nCarica prima le bollette.")
            return

        nome_suggerito = destinazione_portatile(f"Riepilogo_{self.tipo_bolletta}.pdf")
        file_path, _ = QFileDialog.getSaveFileName(self, "Salva Riepilogo", nome_suggerito, "PDF Files (*.pdf)")
        if not file_path:
            return

        sezioni = [
            (
                "DATI E TOTALI",
                [
                    ("Voci analizzate", str(len(self.dati_ordinati)), None),
                    ("Totale Spesa (Netto)", self.card_netto.lbl_valore.text(), "#27AE60"),
                    ("Totale Consumi", self.card_consumi.lbl_valore.text().replace("\n", "   |   "), None),
                    ("Totale Canone RAI", self.card_rai.lbl_valore.text(), "#C0392B"),
                ],
            ),
            (
                "INDICATORI DI PERFORMANCE",
                [
                    ("Spesa media per voce", self.card_media.lbl_valore.text(), None),
                    ("Prezzo Medio Unitario", self.card_prezzo.lbl_valore.text().replace("\n", "   |   "), "#2980B9"),
                ],
            ),
        ]

        try:
            esporta_pdf_riepilogo(
                file_path,
                f"Report Analisi {self.tipo_bolletta}",
                sezioni,
                colore_principale="#2E86C1",
            )
            self.stato_cambiato.emit(f"Report esportato in {file_path}")
            QMessageBox.information(self, "Successo", f"PDF salvato correttamente:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Errore ReportLab", f"Errore durante la creazione del PDF:\n{e}")

    def aggiorna_grafici(self, dati: list[parser.BollettaEnergia]) -> None:
        self._aggiorna_grafico_costi(dati)
        self._aggiorna_grafico_consumi(dati)

    def _aggiorna_grafico_costi(
        self,
        dati: list[parser.BollettaEnergia],
        messaggio_vuoto: str = "Nessun costo con periodo riconosciuto.",
    ) -> None:
        riepiloghi = raggruppa_mesi_energia(dati)
        mesi = [mese.strftime("%m/%Y") for mese in riepiloghi]
        valori = [r.netto for r in riepiloghi.values()]

        dettagli_per_punto: list[list[str]] = []
        for r in riepiloghi.values():
            dettagli: list[str] = []
            if r.rai != 0:
                dettagli.append(f"Canone RAI: {formatta_euro(float(r.rai))}")
            consumi_str = [
                formatta_valore_consumo(float(val), _ETICHETTE_UNITA[u])
                for u, val in r.consumi.items()
                if val is not None
            ]
            if consumi_str:
                dettagli.append("Consumi: " + " | ".join(consumi_str))
            dettagli_per_punto.append(dettagli)

        serie = prepara_serie_costi(
            etichette=mesi,
            valori=valori,
            titolo="Costi netti per mese di inizio periodo (€)",
            etichetta_asse_y="Costo netto (€)",
            decimali=2,
            dettagli_per_punto=dettagli_per_punto,
        )
        self.vista_costi.aggiorna_serie(serie, messaggio_vuoto=messaggio_vuoto)

    def _aggiorna_grafico_consumi(
        self,
        dati: list[parser.BollettaEnergia],
        messaggio_vuoto: str = "Nessun consumo con periodo e unità riconosciuti.",
    ) -> None:
        serie_map: dict[str, SerieConsumo] = {}
        for unita in ("kwh", "smc"):
            gruppo = [r for r in dati if _GRUPPO_CONSUMO.get(r.unita) == unita]
            riep_unita = raggruppa_mesi_energia(gruppo)
            mesi_unita = [mese.strftime("%m/%Y") for mese in riep_unita]
            valori = [r.consumi[unita] for r in riep_unita.values()]
            label_u = _ETICHETTE_UNITA[unita]
            serie_map[unita] = prepara_serie_consumo(
                etichette=mesi_unita,
                valori=valori,
                unita=label_u,
                titolo=f"Consumi per mese di inizio periodo ({label_u})",
                etichetta_asse_y=f"Consumo ({label_u})",
            )
        self.vista_consumi.aggiorna_serie(serie_map, messaggio_vuoto=messaggio_vuoto)
