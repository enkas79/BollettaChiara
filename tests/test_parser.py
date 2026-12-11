"""Test del parsing puro (stdlib-only, senza GUI)."""
from datetime import date
from decimal import Decimal

import pytest

from bollettachiara import parser
from bollettachiara.versioni import confronta_versioni, parse_versione


def test_converti_numero_formato_italiano():
    assert parser.converti_numero("1.234,56") == Decimal("1234.56")
    assert parser.converti_numero("12,5") == Decimal("12.5")
    assert parser.converti_numero("abc") is None
    assert parser.converti_numero(None) is None


@pytest.mark.parametrize(
    ("testo", "atteso"),
    [
        ("Totale da pagare 1.234,56 €", "1234.56"),
        ("Totale da pagare 1\u202f234,56 €", "1234.56"),
        ("Totale da pagare 123.45 €", "123.45"),
        ("Totale da pagare -25,00 €", "-25.00"),
        ("Totale da pagare −25,00 €", "-25.00"),
        ("Totale da pagare 0,00 €", "0.00"),
        ("Totale bolletta 195,00 €\nTotale da pagare 105,00 €", "105.00"),
        ("Totale da pagare 195,00 €\nTotale bolletta 105,00 €", "195.00"),
    ],
)
def test_importo_energia_integrale_e_priorita(testo: str, atteso: str) -> None:
    dati = parser.estrai_dati_completi(testo)
    assert dati["lordo"] == Decimal(atteso)
    assert dati["netto"] == Decimal(atteso)


@pytest.mark.parametrize(
    ("testo", "consumo", "unita"),
    [
        ("Consumo fatturato kWh 1.234,50", "1234.50", "kwh"),
        ("Consumo totale 1234,567 kWh", "1234.567", "kwh"),
        ("Consumo fatturato Smc -5,25", "-5.25", "smc"),
        ("Consumi fatturati in totale in questa bolletta: 0 Smc", "0", "smc"),
        ("Totale consumo fatturato 45,50", "45.50", "?"),
    ],
)
def test_consumo_energia_integrale(testo: str, consumo: str, unita: str) -> None:
    dati = parser.estrai_dati_completi(testo)
    assert dati["consumo"] == Decimal(consumo)
    assert dati["unita"] == unita


def test_estrai_data_periodo_bolletta():
    testo = "PERIODO BOLLETTA 01.03.2024 - 31.03.2024"
    d, label = parser.estrai_data_competenza(testo)
    assert d == date(2024, 3, 1)
    assert label == "Marzo 2024"


def test_estrai_data_fatturazione_numerica():
    testo = "Periodo di fatturazione: dal 5/2/2024 al 5/3/2024"
    d, label = parser.estrai_data_competenza(testo)
    assert d == date(2024, 2, 5)
    assert label == "Febbraio 2024"


@pytest.mark.parametrize("testo", ["Periodo di fatturazione: dal 5/2/24 al 5/3/24", "5/2/24 - 5/3/24"])
def test_estrai_data_fatturazione_anno_breve(testo: str) -> None:
    assert parser.estrai_data_competenza(testo) == (date(2024, 2, 5), "Febbraio 2024")


def test_estrai_data_riferimento_eni_testuale():
    testo = "Periodo di riferimento da 3 Febbraio 2018 a 23 Marzo 2018"
    d, label = parser.estrai_data_competenza(testo)
    assert d == date(2018, 2, 3)
    assert label == "Febbraio 2018"


def test_estrai_data_periodo_mesi_enel():
    testo = "Periodo di riferimento gennaio - febbraio 2014"
    d, label = parser.estrai_data_competenza(testo)
    assert d == date(2014, 1, 1)
    assert label == "Gennaio 2014"


def test_estrai_data_nessun_match_ritorna_none():
    d, label = parser.estrai_data_competenza("nessuna data qui")
    assert d is None
    assert label is None


def test_estrai_data_sorgenia_periodo_fatturazione_mese():
    """Sorgenia: pagina 1 ha 'Periodo di fatturazione Settembre 2026', ma lo
    scontrino di pagina 2 contiene 'Periodo Ottobre 2026' (riga canone RAI).
    Il parser deve prendere Settembre, non Ottobre."""
    testo = (
        "Periodo di fatturazione Settembre 2026\n"
        "Consumo totale del periodo fatturato 199,8 kWh\n"
        "...\n"
        "Canone di abbonamento alla televisione per uso privato 9,00 €\n"
        "Periodo Ottobre 2026 9,00 €\n"
        "TOTALE DA PAGARE 104,43 €\n"
    )
    d, label = parser.estrai_data_competenza(testo)
    assert d == date(2026, 9, 1)
    assert label == "Settembre 2026"


def test_estrai_dati_bolletta_enel():
    testo = """
    Totale da pagare 123,45 €
    Canone RAI 90,00 €
    Consumo Fatturato kWh 379
    """
    dati = parser.estrai_dati_completi(testo)
    assert dati["lordo"] == Decimal("123.45")
    assert dati["rai"] == 90.00
    assert dati["netto"] == Decimal("33.45")
    assert dati["consumo"] == 379.0
    assert dati["unita"] == "kwh"


def test_estrai_dati_bolletta_gas_pulsee():
    testo = "CONSUMI FATTURATI IN TOTALE ... IN QUESTA BOLLETTA: 136,0 smc Totale bolletta 246,67"
    dati = parser.estrai_dati_completi(testo)
    assert dati["consumo"] == 136.0
    assert dati["unita"] == "smc"
    assert dati["lordo"] == Decimal("246.67")


def test_estrai_dati_bolletta_ascotrade_senza_unita():
    testo = "TOTALE CONSUMO FATTURATO 400,00 ... Euro/Kwh ... Totale da pagare 100,00"
    dati = parser.estrai_dati_completi(testo)
    assert dati["consumo"] == 400.0
    assert dati["unita"] == "kwh"


def test_estrai_dati_bolletta_somma_fasce():
    testo = "F1 10,5 F2 20,5 F3 30,0 Totale da pagare 50,00"
    dati = parser.estrai_dati_completi(testo)
    assert dati["consumo"] == 61.0
    assert dati["unita"] == "kwh"
    assert dati["msg"] == "Somma Fasce"


def test_estrai_dati_bolletta_nessun_dato():
    dati = parser.estrai_dati_completi("testo senza campi utili")
    assert dati["lordo"] is None
    assert dati["netto"] is None
    assert dati["consumo"] is None
    assert dati["msg"] == "N.D."


def test_rai_maggiore_del_lordo_azzerato():
    testo = "Totale da pagare 50,00 Canone RAI 999,00"
    dati = parser.estrai_dati_completi(testo)
    assert dati["rai"] == 0.0


def test_bolletta_duale_engie():
    testo = """
    IMPORTO DA PAGARE 491,05 €
    TOTALE FORNITURA SALVO CONGUAGLIO € 246,67
    CONSUMO GAS 136 smc
    CONSUMO LUCE 461 kWh
    Canone RAI 90,00
    """
    dati = parser.estrai_dati_bolletta(testo)
    assert len(dati) == 2
    gas, luce = dati
    assert gas["unita"] == "smc" and gas["consumo"] == 136.0
    assert luce["unita"] == "kwh" and luce["consumo"] == 461.0
    assert luce["lordo"] == Decimal("244.38")


def test_bolletta_duale_eni():
    testo = """
    CONSUMO GAS ... CONSUMO LUCE
    Totale gas** 99,41 €
    Totale fornitura gas smc 127
    Totale luce** 75,55 €
    Totale fornitura luce kWh 393
    Canone di abbonamento RAI 90,00
    """
    dati = parser.estrai_dati_bolletta(testo)
    assert len(dati) == 2
    gas, luce = dati
    assert gas["lordo"] == Decimal("99.41") and gas["consumo"] == 127.0
    assert luce["netto"] == Decimal("75.55") and luce["rai"] == 90.00
    assert luce["consumo"] == 393.0


def test_record_energia_avvisi_periodo_mancante():
    records = parser.estrai_record_energia("Totale da pagare 10,00", "bolletta.pdf")
    assert len(records) == 1
    assert records[0].data_sort is None
    assert records[0].incerto
    assert any("periodo" in a for a in records[0].avvisi)


def test_record_energia_completo_non_incerto():
    testo = "PERIODO BOLLETTA 01.01.2024 - 31.01.2024 Totale da pagare 80,00 Consumo fatturato kWh 200"
    records = parser.estrai_record_energia(testo, "b.pdf")
    assert not records[0].incerto
    assert records[0].data_sort == date(2024, 1, 1)


def test_record_energia_con_zero_o_credito_e_completo() -> None:
    periodo = "PERIODO BOLLETTA 01.01.2024 - 31.01.2024"
    testo = f"{periodo}\nTotale da pagare -25,00\nConsumo fatturato kWh 0"
    record = parser.estrai_record_energia(testo, "credito.pdf")[0]
    assert record.consumo == 0
    assert record.netto == -25
    assert not record.incerto


def test_classifica_tipo():
    class R:
        def __init__(self, u):
            self.unita = u
    assert parser.classifica_tipo([R("kwh"), R("smc")]) == "Luce e Gas"
    assert parser.classifica_tipo([R("kwh")]) == "Luce"
    assert parser.classifica_tipo([R("smc")]) == "Gas"
    assert parser.classifica_tipo([]) == "Bollette"


def test_ats_valida():
    testo = """
    Periodo di fatturazione: dal 01/01/2024 al 31/01/2024
    Totale da pagare 45,50 Euro
    Totale Consumi fatturati: 30
    """
    rec = parser.analizza_ats_testo(testo, "ats.pdf")
    assert rec is not None
    assert rec.giorni == 31
    assert rec.importo == Decimal("45.50")
    assert rec.mc == 30.0
    assert rec.costo_die == Decimal("45.50") / 31
    assert not rec.avvisi


def test_ats_senza_periodo():
    assert parser.analizza_ats_testo("niente", "x.pdf") is None
    assert parser.analizza_ats_testo("", "x.pdf") is None


def test_ats_periodo_invalido_avviso():
    testo = """
    Periodo di fatturazione: dal 31/01/2024 al 01/01/2024
    Totale da pagare 10,00 Euro
    Totale Consumi fatturati: 5
    """
    rec = parser.analizza_ats_testo(testo, "ats.pdf")
    assert rec is not None
    assert rec.giorni == 0
    assert rec.costo_die is None
    assert rec.mc_die is None
    assert any("giorni" in a for a in rec.avvisi)


def test_ats_importo_con_migliaia_e_consumo_zero() -> None:
    testo = "Periodo di fatturazione: dal 01/01/2024 al 31/01/2024\n"
    record = parser.analizza_ats_testo(testo + "Totale da pagare 1.234,56 €\nTotale Consumi fatturati: 0", "ats.pdf")
    assert record is not None
    assert record.importo == Decimal("1234.56")
    assert record.mc == 0
    assert not record.avvisi


def test_ats_campi_assenti_non_generano_zeri() -> None:
    record = parser.analizza_ats_testo("Periodo di fatturazione: dal 01/01/2024 al 31/01/2024", "ats.pdf")
    assert record is not None
    assert record.importo is None
    assert record.mc is None
    assert record.costo_die is None
    assert record.mc_die is None


def test_versioni_parse():
    assert parse_versione("v1.2.3") == (1, 2, 3)
    assert parse_versione("1.2") == (1, 2, 0)
    assert parse_versione("abc") is None
    assert parse_versione("") is None


def test_versioni_confronto():
    assert confronta_versioni("1.3.0", "1.2.2")
    assert not confronta_versioni("1.2.2", "1.2.2")
    assert not confronta_versioni("1.2.1", "1.2.2")
    assert not confronta_versioni("bad", "1.2.2")
