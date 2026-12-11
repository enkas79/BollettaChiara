from datetime import date
from decimal import Decimal

from bollettachiara.parser import BollettaAcqua, BollettaEnergia, analizza_ats_testo, estrai_record_energia
from bollettachiara.statistiche import raggruppa_mesi_energia, riepiloga_acqua, riepiloga_energia


def _energia(testo: str) -> BollettaEnergia:
    return estrai_record_energia(testo, "energia.pdf")[0]


def _acqua(periodo: str, valori: str) -> BollettaAcqua:
    record = analizza_ats_testo(f"Periodo di fatturazione: {periodo}\n{valori}", "acqua.pdf")
    assert record is not None
    return record


def test_energia_tiene_separati_kwh_e_smc() -> None:
    riepilogo = riepiloga_energia([
        _energia("Totale da pagare 60,00\nConsumo fatturato kWh 100"),
        _energia("Totale da pagare 40,00\nConsumo fatturato Smc 10"),
    ])
    assert riepilogo.netto == 100
    assert riepilogo.media_per_voce == 50
    assert riepilogo.consumi == {"kwh": Decimal(100), "smc": Decimal(10)}
    assert riepilogo.prezzi_unitari == {"kwh": Decimal("0.6"), "smc": Decimal(4)}


def test_prezzo_ponderato_usa_tutte_le_coppie_conosciute() -> None:
    riepilogo = riepiloga_energia([
        _energia("Totale da pagare 30,00\nConsumo fatturato kWh 100"),
        _energia("Totale da pagare 30,00\nConsumo fatturato kWh 50"),
        _energia("Totale da pagare 10,00\nConsumo fatturato kWh 0"),
        _energia("Consumo fatturato kWh 75"),
        _energia("Totale da pagare 50,00"),
    ])
    assert riepilogo.netto == 120
    assert riepilogo.media_per_voce == 30
    assert riepilogo.consumi["kwh"] == 225
    assert riepilogo.prezzi_unitari["kwh"] == Decimal(70) / 150
    assert riepilogo.prezzi_unitari["smc"] is None


def test_grafico_raggruppa_il_mese_e_ignora_il_periodo_sconosciuto() -> None:
    records = [
        _energia("Periodo di fatturazione Febbraio 2026\nTotale da pagare 0,00\nConsumo fatturato kWh 0"),
        _energia("Periodo di fatturazione: dal 12/1/2026 al 31/1/2026\n"
                 "Totale da pagare 60,00\nConsumo fatturato kWh 100"),
        _energia("Periodo di fatturazione Gennaio 2026\nTotale da pagare 40,00\nConsumo fatturato Smc 10"),
        _energia("Totale da pagare 123,00"),
    ]
    mensili = raggruppa_mesi_energia(records)
    assert list(mensili) == [date(2026, 1, 1), date(2026, 2, 1)]
    assert mensili[date(2026, 1, 1)].netto == 100
    assert mensili[date(2026, 1, 1)].consumi == {"kwh": Decimal(100), "smc": Decimal(10)}
    assert mensili[date(2026, 2, 1)].consumi == {"kwh": Decimal(0), "smc": None}


def test_acqua_proiezione_solo_con_periodo_e_importo_disponibili() -> None:
    valido = _acqua("dal 01/01/2026 al 31/01/2026", "Totale da pagare 31,00 Euro\nTotale Consumi fatturati 10")
    invertito = _acqua("dal 31/01/2026 al 01/01/2026", "Totale da pagare 31,00 Euro")
    incompleto = _acqua("dal 01/02/2026 al 28/02/2026", "Totale Consumi fatturati 15")
    riepilogo = riepiloga_acqua([valido, invertito, incompleto])
    assert riepilogo.importo == 62
    assert riepilogo.consumo == 25
    assert riepilogo.prezzo_unitario == Decimal("3.1")
    assert riepilogo.proiezione_annua == 365
    assert riepiloga_acqua([invertito, incompleto]).proiezione_annua is None


def test_riepiloghi_vuoti_e_zero_reale_restano_distinti() -> None:
    assert riepiloga_energia([]).netto is None
    assert riepiloga_acqua([]).proiezione_annua is None
    zero = _acqua("dal 01/01/2026 al 31/01/2026", "Totale da pagare 0,00 Euro\nTotale Consumi fatturati 0")
    riepilogo = riepiloga_acqua([zero])
    assert riepilogo.importo == 0
    assert riepilogo.consumo == 0
    assert riepilogo.prezzo_unitario is None
    assert riepilogo.proiezione_annua == 0
