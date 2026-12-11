"""Test mirati per il Grafico Costi: formattazione Euro, casi limite, tooltip e layout."""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("matplotlib")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

from bollettachiara import parser  # noqa: E402
from bollettachiara.grafico_costi import (  # noqa: E402
    formatta_euro,
    formatta_tooltip_costo,
    prepara_serie_costi,
)
from main import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QtWidgets.QApplication:
    app = QtWidgets.QApplication.instance()
    if not isinstance(app, QtWidgets.QApplication):
        app = QtWidgets.QApplication([])
    return app


def test_formatta_euro_e_conguagli() -> None:
    assert formatta_euro(52.02) == "€ 52,02"
    assert formatta_euro(1234.5) == "€ 1.234,50"
    assert formatta_euro(-25.0) == "-€ 25,00"
    assert formatta_euro(0.0) == "€ 0,00"
    assert formatta_euro(1.234, decimali=3, suffisso=" /gg") == "€ 1,234 /gg"
    assert formatta_euro(12500.0, compatto=True) == "€ 12,5k"


def test_prepara_serie_costi_casi_limite_e_dettagli() -> None:
    vuota = prepara_serie_costi([], [], "Vuota")
    assert not vuota.disponibile
    assert vuota.media is None
    assert vuota.totale is None

    conguaglio = prepara_serie_costi(
        etichette=["01/2026", "02/2026"],
        valori=[Decimal("80.00"), Decimal("-25.00")],
        titolo="Costi",
        dettagli_per_punto=[["Canone RAI: € 9,00"], ["Consumi: 10 Smc"]],
    )
    assert conguaglio.disponibile
    assert conguaglio.totale == pytest.approx(55.0)
    assert conguaglio.media == pytest.approx(27.5)
    assert conguaglio.punti[1].delta_precedente == pytest.approx(-105.0)

    tooltip = formatta_tooltip_costo(conguaglio.punti[0], media=conguaglio.media)
    assert "01/2026" in tooltip
    assert "€ 80,00" in tooltip
    assert "Canone RAI: € 9,00" in tooltip


def test_vista_grafico_costi_filtri_conguagli_e_reset(qapp: QtWidgets.QApplication) -> None:
    win = MainWindow()
    win.show()
    tab_e = win.tab_energia
    vista = tab_e.vista_costi

    # 1. Stato iniziale vuoto
    assert not vista.canvas.isVisible()
    assert not vista.toolbar.isEnabled()

    # 2. Serie con conguaglio negativo e Canone RAI
    tab_e.tabs.setCurrentWidget(tab_e.tab_costi)
    rec_pos = parser.BollettaEnergia(
        data_sort=date(2026, 1, 1),
        display="Gennaio 2026",
        lordo=Decimal("109.00"),
        rai=Decimal("9.00"),
        netto=Decimal("100.00"),
        consumo=Decimal("250"),
        unita="kwh",
        msg="OK",
        nome_file="luce_gen.pdf",
    )
    rec_neg = parser.BollettaEnergia(
        data_sort=date(2026, 2, 1),
        display="Febbraio 2026",
        lordo=Decimal("-25.00"),
        rai=Decimal("0"),
        netto=Decimal("-25.00"),
        consumo=Decimal("0"),
        unita="kwh",
        msg="OK",
        nome_file="conguaglio_feb.pdf",
    )
    tab_e._on_parsing_finito([rec_pos, rec_neg], [], False)
    qapp.processEvents()

    assert vista.toolbar.isEnabled()
    assert vista.canvas.isVisible()
    y_low, y_high = vista.canvas.axes.get_ylim()
    assert y_low < 0.0 < y_high
    assert "Media:" in vista.lbl_riepilogo.text()
    assert "Totale:" in vista.lbl_riepilogo.text()

    # Tooltip con dettagli reali del modello
    serie_e = vista.canvas._serie
    assert serie_e is not None
    vista.canvas._mostra_tooltip(serie_e.punti[0])
    assert vista.canvas._annotation is not None
    assert "Canone RAI: € 9,00" in vista.canvas._annotation.get_text()
    vista.canvas._rimuovi_tooltip(ridisegna=True)
    assert vista.canvas._annotation is None

    # Toggle Linea / Barre e Media
    vista.btn_linea.click()
    qapp.processEvents()
    assert vista._tipo_grafico == "linea"
    vista.chk_media.setChecked(False)
    qapp.processEvents()
    assert not vista._mostra_media
    vista.chk_media.setChecked(True)
    vista.btn_barre.click()

    # Filtro testo -> aggiorna grafico costi, preserva sidebar KPI
    totale_sidebar_prima = tab_e.card_netto.lbl_valore.text()
    tab_e.txt_filtro.setText("conguaglio")
    qapp.processEvents()
    assert tab_e.card_netto.lbl_valore.text() == totale_sidebar_prima
    assert vista.canvas._serie is not None
    assert len(vista.canvas._serie.punti) == 1

    # Filtro Solo avvisi senza voci incerte -> stato vuoto filtrato
    tab_e.chk_solo_avvisi.setChecked(True)
    qapp.processEvents()
    assert not vista.canvas.isVisible()
    assert "filtri" in vista.lbl_vuoto.text().lower()

    # Rimozione filtri e verifica AcquaTab (€/gg + dettagli)
    tab_e.chk_solo_avvisi.setChecked(False)
    tab_e.txt_filtro.clear()
    win.btn_nav_acqua.click()
    win.tab_acqua.tabs.setCurrentWidget(win.tab_acqua.tab_costi)
    acqua_zero = parser.BollettaAcqua(
        periodo="01/01/2026 - 31/01/2026",
        data_fine=date(2026, 1, 31),
        giorni=31,
        importo=Decimal("0.00"),
        mc=Decimal("0"),
        costo_die=Decimal("0.00"),
        mc_die=Decimal("0.00"),
        file="acqua_zero.pdf",
    )
    win.tab_acqua._on_parsing_finito([acqua_zero], [], False)
    qapp.processEvents()
    vista_a = win.tab_acqua.vista_costi
    assert vista_a.canvas.isVisible()
    assert vista_a.canvas.axes.get_ylim() == (0.0, 1.0)
    assert vista_a.canvas._serie is not None
    vista_a.canvas._mostra_tooltip(vista_a.canvas._serie.punti[0])
    assert vista_a.canvas._annotation is not None
    assert "Totale bolletta:" in vista_a.canvas._annotation.get_text()

    # Reset pulito
    tab_e.reset_tutto()
    win.tab_acqua.reset_tutto()
    qapp.processEvents()
    assert not vista.canvas.isVisible()
    assert not vista_a.canvas.isVisible()
    win.close()
