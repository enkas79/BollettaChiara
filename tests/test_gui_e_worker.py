"""Test su tema QSS, widget comuni, worker con annullamento e GUI headless."""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

from bollettachiara import parser  # noqa: E402
from bollettachiara.lavoratori import WorkerAcqua, WorkerEnergia, crea_worker_parsing  # noqa: E402
from bollettachiara.tema import TEMA_CHIARO, TEMA_SCURO, applica_tema, carica_template_qss, genera_qss  # noqa: E402
from bollettachiara.widget_comuni import NumericTableItem  # noqa: E402
from main import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QtWidgets.QApplication:
    app = QtWidgets.QApplication.instance()
    if not isinstance(app, QtWidgets.QApplication):
        app = QtWidgets.QApplication([])
    return app


def test_qss_risolve_tutti_i_token() -> None:
    template = carica_template_qss()
    assert template
    for palette in (TEMA_CHIARO, TEMA_SCURO):
        qss = genera_qss(palette, template)
        assert "{{" not in qss
        assert "}}" not in qss
        assert palette.bg_app in qss


def test_numeric_table_item_ordinamento_numerico_e_none() -> None:
    item_45 = NumericTableItem("€ 45.00", 45.0)
    item_120 = NumericTableItem("€ 120.00", 120.0)
    item_none = NumericTableItem("—", None)
    assert item_45 < item_120
    assert item_120 < item_none


def test_worker_energia_pdf_senza_testo_e_annullamento(tmp_path: Path) -> None:
    f1 = tmp_path / "vuoto.pdf"
    f2 = tmp_path / "valido.pdf"
    f1.write_bytes(b"%PDF-1.4")
    f2.write_bytes(b"%PDF-1.4")

    risultati: list[tuple[list[object], list[str], bool]] = []
    worker = crea_worker_parsing("energia", [f1, f2])
    assert isinstance(worker, WorkerEnergia)
    worker.segnali.finito.connect(lambda rec, salt, ann: risultati.append((rec, salt, ann)))

    with patch("bollettachiara.lavoratori.estrai_testo", return_value="\n\n"):
        worker.run()

    assert len(risultati) == 1
    records, saltati, annullato = risultati[0]
    assert records == []
    assert not annullato
    assert len(saltati) == 2
    assert "senza testo selezionabile" in saltati[0]


def test_worker_acqua_annullamento_cooperativo(tmp_path: Path) -> None:
    f1 = tmp_path / "a.pdf"
    f2 = tmp_path / "b.pdf"
    f1.write_bytes(b"%PDF-1.4")
    f2.write_bytes(b"%PDF-1.4")

    risultati: list[tuple[list[object], list[str], bool]] = []
    worker = WorkerAcqua([f1, f2])
    worker.segnali.finito.connect(lambda rec, salt, ann: risultati.append((rec, salt, ann)))
    worker.richiedi_annullamento()
    worker.run()

    assert len(risultati) == 1
    records, saltati, annullato = risultati[0]
    assert records == []
    assert saltati == []
    assert annullato is True


def test_mainwindow_temi_filtri_e_reset(qapp: QtWidgets.QApplication) -> None:
    win = MainWindow()
    win.imposta_tema("scuro")
    assert win._palette.nome == "scuro"
    win.imposta_tema("chiaro")
    assert win._palette.nome == "chiaro"
    applica_tema(qapp, "chiaro")

    rec_ok = parser.BollettaEnergia(
        data_sort=date(2026, 1, 1),
        display="Gennaio 2026",
        lordo=Decimal("100.00"),
        rai=Decimal("9.00"),
        netto=Decimal("91.00"),
        consumo=Decimal("200"),
        unita="kwh",
        msg="OK",
        nome_file="luce_gen.pdf",
    )
    rec_warn = parser.BollettaEnergia(
        data_sort=None,
        display="N.D.",
        lordo=Decimal("50.00"),
        rai=Decimal("0"),
        netto=Decimal("50.00"),
        consumo=None,
        unita="?",
        msg="N.D.",
        nome_file="incerta.pdf",
        avvisi=["periodo mancante"],
    )

    win.tab_energia._on_parsing_finito([rec_ok, rec_warn], [], False)
    assert win.tab_energia.stack.currentIndex() == 1
    assert win.tab_energia.table.rowCount() == 2
    assert not win.tab_energia.table.isColumnHidden(2)

    win.tab_energia.chk_solo_avvisi.setChecked(True)
    visibili_avvisi = [
        not win.tab_energia.table.isRowHidden(r) for r in range(win.tab_energia.table.rowCount())
    ]
    assert sum(visibili_avvisi) == 1

    win.tab_energia.chk_solo_avvisi.setChecked(False)
    win.tab_energia.txt_filtro.setText("gennaio")
    visibili_filtro = [
        not win.tab_energia.table.isRowHidden(r) for r in range(win.tab_energia.table.rowCount())
    ]
    assert sum(visibili_filtro) == 1

    win.tab_energia.reset_tutto()
    assert win.tab_energia.stack.currentIndex() == 0
    assert win.tab_energia.table.rowCount() == 0

    acqua_rec = parser.BollettaAcqua(
        periodo="01/01/2026 - 31/01/2026",
        data_fine=date(2026, 1, 31),
        giorni=31,
        importo=Decimal("31.00"),
        mc=Decimal("10"),
        costo_die=Decimal("1.00"),
        mc_die=Decimal("0.323"),
        file="acqua_gen.pdf",
    )
    win.tab_acqua._on_parsing_finito([acqua_rec], [], False)
    assert win.tab_acqua.stack.currentIndex() == 1
    assert win.tab_acqua.table.rowCount() == 1
    win.close()
