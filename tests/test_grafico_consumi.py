"""Test mirati per il Grafico Consumi: calcoli, casi limite, interattività e layout."""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("matplotlib")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

from bollettachiara import parser  # noqa: E402
from bollettachiara.grafico_consumi import (  # noqa: E402
    calcola_passo_etichette,
    formatta_tooltip_punto,
    formatta_valore_consumo,
    prepara_serie_consumo,
)
from main import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QtWidgets.QApplication:
    app = QtWidgets.QApplication.instance()
    if not isinstance(app, QtWidgets.QApplication):
        app = QtWidgets.QApplication([])
    return app


def test_prepara_serie_vuota_e_tutti_nulli() -> None:
    vuota = prepara_serie_consumo([], [], "Smc", "Titolo", "Consumo (Smc)")
    assert not vuota.disponibile
    assert vuota.media is None

    nulli = prepara_serie_consumo(["01/2026", "02/2026"], [None, None], "kWh", "Titolo", "Consumo (kWh)")
    assert not nulli.disponibile
    assert nulli.media is None


def test_prepara_serie_un_solo_punto_e_tutti_zero() -> None:
    uno = prepara_serie_consumo(["01/2026"], [Decimal("136.5")], "Smc", "Gas", "Consumo (Smc)")
    assert uno.disponibile
    assert uno.media == pytest.approx(136.5)
    assert uno.punti[0].delta_precedente is None
    assert uno.punti[0].delta_media == pytest.approx(0.0)
    tooltip = formatta_tooltip_punto(uno.punti[0], "Smc", uno.media)
    assert "01/2026" in tooltip
    assert "136,5 Smc" in tooltip

    zeri = prepara_serie_consumo(["01/2026", "02/2026"], [Decimal("0"), Decimal("0")], "kWh", "Luce", "kWh")
    assert zeri.disponibile
    assert zeri.media == 0.0
    tooltip_zero = formatta_tooltip_punto(zeri.punti[1], "kWh", zeri.media)
    assert "0 kWh" in tooltip_zero


def test_prepara_serie_con_buchi_e_passo_etichette() -> None:
    serie = prepara_serie_consumo(
        ["01/2026", "02/2026", "03/2026"],
        [Decimal("100"), None, Decimal("140")],
        "kWh",
        "Luce",
        "Consumo (kWh)",
    )
    assert serie.disponibile
    assert serie.media == pytest.approx(120.0)
    assert serie.punti[1].valore is None
    assert serie.punti[2].delta_precedente is None
    assert serie.punti[2].delta_media == pytest.approx(20.0)

    assert formatta_valore_consumo(12500.0, "kWh", compatto=True) == "12.5k"
    assert calcola_passo_etichette(24, 600.0) > 1
    assert calcola_passo_etichette(4, 600.0) == 1


def test_vista_grafico_consumi_casi_limite_e_filtri(qapp: QtWidgets.QApplication) -> None:
    win = MainWindow()
    win.show()
    tab_e = win.tab_energia
    vista = tab_e.vista_consumi

    # 1. Stato iniziale vuoto
    assert not vista.splitter_grafici.isVisible()
    assert not vista.toolbar.isEnabled()

    # 2. Un solo punto Smc -> solo canvas smc visibile, nessuna eccezione su toggle/media/tooltip
    tab_e.tabs.setCurrentWidget(tab_e.tab_consumi)
    rec_unico = parser.BollettaEnergia(
        data_sort=date(2026, 1, 1),
        display="Gennaio 2026",
        lordo=Decimal("80.00"),
        rai=Decimal("0"),
        netto=Decimal("80.00"),
        consumo=Decimal("120"),
        unita="smc",
        msg="OK",
        nome_file="gas_gen.pdf",
    )
    tab_e._on_parsing_finito([rec_unico], [], False)
    qapp.processEvents()
    assert vista.toolbar.isEnabled()
    assert not vista.canvases["kwh"].isVisible()
    assert vista.canvases["smc"].isVisible()
    assert vista.canvases["smc"].axes.get_ylabel() == "Consumo (Smc)"

    # Toggle linea / barre / media
    vista.btn_linea.click()
    qapp.processEvents()
    assert vista._tipo_grafico == "linea"
    vista.chk_media.setChecked(False)
    qapp.processEvents()
    assert not vista._mostra_media
    vista.chk_media.setChecked(True)
    vista.btn_barre.click()

    # Tooltip su punto valido e rimozione pulita
    serie_smc = vista._ultime_serie["smc"]
    vista.canvases["smc"]._mostra_tooltip(serie_smc.punti[0])
    assert vista.canvases["smc"]._annotation is not None
    vista.canvases["smc"]._rimuovi_tooltip(ridisegna=True)
    assert vista.canvases["smc"]._annotation is None

    # 3. Filtro Solo avvisi senza voci incerte -> messaggio vuoto per filtri attivi, nessun residuo
    tab_e.chk_solo_avvisi.setChecked(True)
    qapp.processEvents()
    assert not vista.splitter_grafici.isVisible()
    assert "filtri" in vista.lbl_vuoto.text().lower()

    # Rimozione filtro -> torna il grafico
    tab_e.chk_solo_avvisi.setChecked(False)
    qapp.processEvents()
    assert vista.canvases["smc"].isVisible()

    # 4. Tutti zeri + cambio utenza Acqua + Reset
    rec_zero = parser.BollettaEnergia(
        data_sort=date(2026, 2, 1),
        display="Febbraio 2026",
        lordo=Decimal("20.00"),
        rai=Decimal("0"),
        netto=Decimal("20.00"),
        consumo=Decimal("0"),
        unita="kwh",
        msg="OK",
        nome_file="luce_zero.pdf",
    )
    tab_e._on_parsing_finito([rec_zero], [], False)
    qapp.processEvents()
    assert vista.canvases["kwh"].isVisible()
    assert vista.canvases["kwh"].axes.get_ylim() == (0.0, 1.0)

    win.btn_nav_acqua.click()
    win.tab_acqua.tabs.setCurrentWidget(win.tab_acqua.tab_consumi)
    acqua_rec = parser.BollettaAcqua(
        periodo="01/01/2026 - 31/01/2026",
        data_fine=date(2026, 1, 31),
        giorni=31,
        importo=Decimal("31.00"),
        mc=Decimal("14"),
        costo_die=Decimal("1.00"),
        mc_die=Decimal("0.452"),
        file="acqua_gen.pdf",
    )
    win.tab_acqua._on_parsing_finito([acqua_rec], [], False)
    qapp.processEvents()
    assert win.tab_acqua.vista_consumi.canvases["mc"].isVisible()
    assert win.tab_acqua.vista_consumi.canvases["mc"].axes.get_ylabel() == "Consumo (m³)"

    tab_e.reset_tutto()
    win.tab_acqua.reset_tutto()
    qapp.processEvents()
    assert not vista.splitter_grafici.isVisible()
    assert not win.tab_acqua.vista_consumi.splitter_grafici.isVisible()
    win.close()
