"""Calcolo di riepiloghi e raggruppamenti indipendente dalla GUI."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .parser import BollettaAcqua, BollettaEnergia

UNITA_ENERGIA = ("kwh", "smc")
_GRUPPO_CONSUMO = {"kwh": "kwh", "smc": "smc", "mc": "smc"}


@dataclass(frozen=True)
class RiepilogoEnergia:
    netto: Decimal | None
    rai: Decimal
    media_per_voce: Decimal | None
    consumi: dict[str, Decimal | None]
    prezzi_unitari: dict[str, Decimal | None]


@dataclass(frozen=True)
class RiepilogoAcqua:
    importo: Decimal | None
    consumo: Decimal | None
    prezzo_unitario: Decimal | None
    proiezione_annua: Decimal | None


def _somma_disponibili(valori: Iterable[Decimal | None]) -> Decimal | None:
    noti = [valore for valore in valori if valore is not None]
    return sum(noti, Decimal(0)) if noti else None


def _rapporto_ponderato(valori: Iterable[tuple[Decimal | None, Decimal | None]]) -> Decimal | None:
    coppie = [(importo, quantita) for importo, quantita in valori if importo is not None and quantita is not None]
    denominatore = sum((quantita for _, quantita in coppie), Decimal(0))
    if denominatore <= 0:
        return None
    return sum((importo for importo, _ in coppie), Decimal(0)) / denominatore


def riepiloga_energia(records: list[BollettaEnergia]) -> RiepilogoEnergia:
    netti = [r.netto for r in records if r.netto is not None]
    netto = sum(netti, Decimal(0)) if netti else None
    consumi = {}
    prezzi_unitari = {}
    for unita in UNITA_ENERGIA:
        gruppo = [r for r in records if _GRUPPO_CONSUMO.get(r.unita) == unita]
        consumi[unita] = _somma_disponibili(r.consumo for r in gruppo)
        prezzi_unitari[unita] = _rapporto_ponderato((r.netto, r.consumo) for r in gruppo)
    return RiepilogoEnergia(
        netto=netto,
        rai=sum((r.rai for r in records), Decimal(0)),
        media_per_voce=netto / len(netti) if netto is not None else None,
        consumi=consumi,
        prezzi_unitari=prezzi_unitari,
    )


def raggruppa_mesi_energia(records: list[BollettaEnergia]) -> dict[date, RiepilogoEnergia]:
    gruppi: dict[date, list[BollettaEnergia]] = {}
    for record in records:
        if record.data_sort is not None:
            mese = record.data_sort.replace(day=1)
            gruppi.setdefault(mese, []).append(record)
    return {mese: riepiloga_energia(gruppi[mese]) for mese in sorted(gruppi)}


def riepiloga_acqua(records: list[BollettaAcqua]) -> RiepilogoAcqua:
    costo_giornaliero = _rapporto_ponderato(
        (r.importo, Decimal(r.giorni)) for r in records if r.giorni > 0)
    return RiepilogoAcqua(
        importo=_somma_disponibili(r.importo for r in records),
        consumo=_somma_disponibili(r.mc for r in records),
        prezzo_unitario=_rapporto_ponderato((r.importo, r.mc) for r in records),
        proiezione_annua=costo_giornaliero * 365 if costo_giornaliero is not None else None,
    )
