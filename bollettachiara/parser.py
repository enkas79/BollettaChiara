"""Parsing puro (stdlib-only) dei testi estratti dalle bollette PDF.

Questo modulo non dipende da PyQt6/matplotlib/pdfplumber: riceve il testo
già estratto e restituisce dataclass, così è testabile con pytest senza GUI.
Le schede (tab_energia, tab_acqua) si occupano solo di estrarre il testo
dai PDF e di presentare i risultati.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

NOMI_MESI = ["", "Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno",
             "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]

_MESI_ALT = "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre"
_MESI_DICT = {m.lower(): i for i, m in enumerate(NOMI_MESI) if m}
_INTERO = r"(?:\d{1,3}(?:\.\d{3})+|\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)"
_INIZIO_NUMERO = r"(?<![\d.,+\-−])[+\-−]?"
_FINE_NUMERO = r"(?!\d|[.,]\d)"
_IMPORTO = rf"{_INIZIO_NUMERO}{_INTERO}[.,]\d{{2}}{_FINE_NUMERO}"
_CONSUMO = rf"{_INIZIO_NUMERO}{_INTERO}(?:[.,]\d+)?{_FINE_NUMERO}"
_MIGLIAIA_CON_PUNTO = re.compile(r"[+-]?[1-9]\d{0,2}(?:\.\d{3})+")
_ETICHETTE_TOTALI = ("totale da pagare", "totale bolletta", "totale fattura", "importo totale", "totale spesa")


def converti_numero(valore: str | None) -> Decimal | None:
    """Legge numeri italiani e decimali con punto, preservando il segno."""
    if valore is None or re.fullmatch(_CONSUMO, valore.strip()) is None:
        return None
    return _decimale_da_match(valore.strip())


def _decimale_da_match(testo: str) -> Decimal:
    testo = re.sub(r"[ \u00a0\u202f]", "", testo.replace("−", "-"))
    if "," in testo:
        testo = testo.replace(".", "").replace(",", ".")
    elif _MIGLIAIA_CON_PUNTO.fullmatch(testo):
        testo = testo.replace(".", "")
    elif testo.count(".") > 1:
        intera, decimali = testo.rsplit(".", 1)
        testo = f"{intera.replace('.', '')}.{decimali}"
    return Decimal(testo)


def _anno_esteso(anno: str) -> int:
    return int(anno) + 2000 if len(anno) == 2 else int(anno)


@dataclass
class BollettaEnergia:
    """Un record di bolletta Luce/Gas pronto per tabella/grafici."""
    data_sort: date | None
    display: str
    lordo: Decimal | None
    rai: Decimal
    netto: Decimal | None
    consumo: Decimal | None
    unita: str
    msg: str
    nome_file: str
    avvisi: list[str] = field(default_factory=list)

    @property
    def incerto(self) -> bool:
        return bool(self.avvisi) or self.data_sort is None or self.lordo is None or self.consumo is None


@dataclass
class BollettaAcqua:
    """Un record di bolletta ATS (acqua)."""
    periodo: str
    data_fine: date
    giorni: int
    importo: Decimal | None
    mc: Decimal | None
    costo_die: Decimal | None
    mc_die: Decimal | None
    file: str
    avvisi: list[str] = field(default_factory=list)


def estrai_data_competenza(testo):
    """Estrae (data_sort, etichetta) dal periodo di competenza della bolletta.

    Restituisce (None, None) se nessun formato è riconosciuto (prima
    restituiva la sentinella date(2999, 1, 1) che ordinava silenziosamente
    in fondo alla lista).
    """
    pat_periodo = re.compile(
        r"PERIODO\s+BOLLETTA\s*(\d{2}\.\d{2}\.\d{4})\s*-\s*(\d{2}\.\d{2}\.\d{4})",
        re.IGNORECASE)
    match_periodo = pat_periodo.search(testo)
    if match_periodo:
        try:
            d1, m1, y1 = match_periodo.group(1).split('.')
            return date(int(y1), int(m1), int(d1)), f"{NOMI_MESI[int(m1)]} {y1}"
        except (ValueError, IndexError):
            pass

    pat_fatturazione = re.compile(
        r"Periodo\s+di\s+fatturazione\s*:?\s*dal\s*(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})\b"
        r"\s*al\s*(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})\b",
        re.IGNORECASE)
    match_fatturazione = pat_fatturazione.search(testo)
    if match_fatturazione:
        d, m, y = (match_fatturazione.group(1), match_fatturazione.group(2),
                   match_fatturazione.group(3))
        try:
            anno = _anno_esteso(y)
            return date(anno, int(m), int(d)), f"{NOMI_MESI[int(m)]} {anno}"
        except ValueError:
            pass

    pat_periodo_riferimento = re.compile(
        rf"Periodo\s+di\s+riferimento.{{0,40}}?da\s+(\d{{1,2}})\s+({_MESI_ALT})\s+(20\d{{2}})",
        re.IGNORECASE | re.DOTALL)
    match_periodo_riferimento = pat_periodo_riferimento.search(testo)
    if match_periodo_riferimento:
        gg = match_periodo_riferimento.group(1)
        nm = match_periodo_riferimento.group(2).lower()
        anno = match_periodo_riferimento.group(3)
        try:
            idx = _MESI_DICT[nm]
            return date(int(anno), idx, int(gg)), f"{nm.capitalize()} {anno}"
        except (KeyError, ValueError):
            pass

    # Formato Sorgenia: "Periodo di fatturazione Settembre 2026" (mese
    # testuale, senza date numeriche). Va controllato PRIMA di
    # pat_periodo_mese: in queste bollette lo scontrino di pagina 2
    # contiene anche "Periodo Ottobre 2026" (riga del canone RAI,
    # addebitato nel mese successivo), che il pattern generico
    # intercetterebbe per primo dando il mese sbagliato.
    pat_fatturazione_mese = re.compile(
        rf"Periodo\s+di\s+fatturazione\s*:?\s*({_MESI_ALT})\s+(20\d{{2}})",
        re.IGNORECASE)
    match_fatt_mese = pat_fatturazione_mese.search(testo)
    if match_fatt_mese:
        nm = match_fatt_mese.group(1).lower()
        anno = match_fatt_mese.group(2)
        idx = _MESI_DICT[nm]
        return date(int(anno), idx, 1), f"{nm.capitalize()} {anno}"

    pat_periodo_mese = re.compile(
        rf"Periodo(?:\s+di\s+riferimento)?\s+({_MESI_ALT})\s*[-–]?\s*(?:{_MESI_ALT})?\s+(20\d{{2}})",
        re.IGNORECASE)
    match_periodo_mese = pat_periodo_mese.search(testo)
    if match_periodo_mese:
        nm = match_periodo_mese.group(1).lower()
        anno = match_periodo_mese.group(2)
        try:
            idx = _MESI_DICT[nm]
            return date(int(anno), idx, 1), f"{nm.capitalize()} {anno}"
        except (KeyError, ValueError):
            pass

    pat_range = re.compile(
        r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})\b\s*(?:al|-)\s*"
        r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})\b",
        re.IGNORECASE)
    match_range = pat_range.search(testo)
    if match_range:
        d, m, y = match_range.group(1), match_range.group(2), match_range.group(3)
        try:
            anno = _anno_esteso(y)
            return date(anno, int(m), int(d)), f"{NOMI_MESI[int(m)]} {anno}"
        except ValueError:
            pass

    pat_mese = re.compile(rf"\b({_MESI_ALT})\s+(20\d{{2}})\b", re.IGNORECASE)
    match = pat_mese.search(testo)
    if match:
        nm = match.group(1).lower()
        anno = match.group(2)
        idx = _MESI_DICT[nm]
        return date(int(anno), idx, 1), f"{nm.capitalize()} {anno}"

    return None, None


def _estrai_dati_luce_gas_combinata(testo):
    """Bolletta unica stile ENGIE (luce + gas). Ritorna lista di dict o None."""
    m_importo = re.search(
        rf"IMPORTO DA PAGARE.*?({_IMPORTO})\s*€", testo, re.DOTALL | re.IGNORECASE)
    m_gas_tot = re.search(
        rf"TOTALE FORNITURA SALVO CONGUAGLIO\s*€?\s*({_IMPORTO})",
        testo, re.DOTALL | re.IGNORECASE)
    m_gas_smc = re.search(
        rf"CONSUMO GAS.*?({_CONSUMO})\s*smc", testo, re.DOTALL | re.IGNORECASE)
    m_luce_kwh = re.search(
        rf"CONSUMO LUCE.*?({_CONSUMO})\s*kWh", testo, re.DOTALL | re.IGNORECASE)

    if not (m_importo and m_gas_tot and m_gas_smc and m_luce_kwh):
        return _estrai_dati_luce_gas_eni(testo)

    importo_totale = _decimale_da_match(m_importo.group(1))
    gas_totale = _decimale_da_match(m_gas_tot.group(1))
    luce_totale = importo_totale - gas_totale
    rai = _estrai_canone_rai(testo, luce_totale)

    return [
        {"lordo": gas_totale, "rai": Decimal(0), "netto": gas_totale,
         "consumo": _decimale_da_match(m_gas_smc.group(1)), "unita": "smc",
         "msg": "Gas (bolletta duale)"},
        {"lordo": luce_totale, "rai": rai, "netto": luce_totale - rai,
         "consumo": _decimale_da_match(m_luce_kwh.group(1)), "unita": "kwh",
         "msg": "Luce (bolletta duale)"},
    ]


def _estrai_dati_luce_gas_eni(testo):
    """Bolletta unica stile Eni gas e luce (dettaglio pagina 2)."""
    m_gas_tot = re.search(rf"Totale\s+gas\**\s*({_IMPORTO})\s*€", testo, re.IGNORECASE)
    m_gas_smc = re.search(rf"Totale\s+fornitura\s+gas\s+smc\s*({_CONSUMO})", testo, re.IGNORECASE)
    m_luce_tot = re.search(rf"Totale\s+luce\**\s*({_IMPORTO})\s*€", testo, re.IGNORECASE)
    m_luce_kwh = re.search(rf"Totale\s+fornitura\s+luce\s+kWh\s*({_CONSUMO})", testo, re.IGNORECASE)

    if not (m_gas_tot and m_gas_smc and m_luce_tot and m_luce_kwh):
        return None

    gas_totale = _decimale_da_match(m_gas_tot.group(1))
    luce_netto = _decimale_da_match(m_luce_tot.group(1))
    rai = _estrai_canone_rai(testo)
    luce_totale = luce_netto + rai

    return [
        {"lordo": gas_totale, "rai": Decimal(0), "netto": gas_totale,
         "consumo": _decimale_da_match(m_gas_smc.group(1)), "unita": "smc",
         "msg": "Gas (bolletta duale Eni)"},
        {"lordo": luce_totale, "rai": rai, "netto": luce_netto,
         "consumo": _decimale_da_match(m_luce_kwh.group(1)), "unita": "kwh",
         "msg": "Luce (bolletta duale Eni)"},
    ]


def estrai_dati_bolletta(testo):
    """Lista di dict dati estratti (1 elemento normale, 2 per bollette duali)."""
    if re.search(r"CONSUMO GAS", testo, re.IGNORECASE) and re.search(r"CONSUMO LUCE", testo, re.IGNORECASE):
        dati_duali = _estrai_dati_luce_gas_combinata(testo)
        if dati_duali:
            return dati_duali
    return [estrai_dati_completi(testo)]


def _estrai_canone_rai(testo: str, lordo: Decimal | None = None) -> Decimal:
    match = re.search(rf"canone\s+(?:di\s+)?(?:rai|tv|abbonamento).*?({_IMPORTO})", testo, re.IGNORECASE)
    rai = _decimale_da_match(match.group(1)) if match else None
    if rai is None or (lordo is not None and lordo > 0 and rai > lordo):
        return Decimal(0)
    return rai


def _estrai_importo_da_pagare(testo: str) -> Decimal | None:
    for etichetta in _ETICHETTE_TOTALI:
        match = re.search(rf"\b{etichetta}\b.*?({_IMPORTO})", testo, re.IGNORECASE)
        if match:
            return _decimale_da_match(match.group(1))
    return None


def estrai_dati_completi(testo):
    """Estrae lordo/rai/netto/consumo da una bolletta luce o gas singola."""
    val_lordo = _estrai_importo_da_pagare(testo)
    val_rai = _estrai_canone_rai(testo, val_lordo)

    consumo = None
    unita = "?"
    msg = "OK"

    reg_gas_pulsee = re.compile(
        r"CONSUMI\s+FATTURATI\s+IN\s+TOTALE.*?IN\s+QUESTA\s+BOLLETTA:?\s*"
        rf"({_CONSUMO})\s*(smc|mc|kwh)\b",
        re.DOTALL | re.IGNORECASE)
    m_gas = reg_gas_pulsee.search(testo)

    reg_consumo_fatturato = re.compile(
        rf"consumo\s+fatturato\s*(kwh|smc|mc)\b\D{{0,15}}?({_CONSUMO})",
        re.IGNORECASE | re.DOTALL)
    m_consumo_fatt = reg_consumo_fatturato.search(testo)

    reg_std = re.compile(
        r"(?:consumi\s+fatturati|consumo\s+totale|totale\s+consumi).*?"
        rf"({_CONSUMO})\s*(kwh|smc|mc)\b",
        re.IGNORECASE | re.DOTALL)
    m_std = reg_std.search(testo)

    reg_tot_fatturato = re.compile(
        rf"totale\s+consumo\s+fatturato\D{{0,5}}?({_CONSUMO})(.{{0,80}})",
        re.IGNORECASE | re.DOTALL)
    m_tot_fatt = reg_tot_fatturato.search(testo)

    if m_gas:
        consumo = _decimale_da_match(m_gas.group(1))
        unita = m_gas.group(2).lower()
        msg = "Gas Pulsee"
    elif m_consumo_fatt:
        consumo = _decimale_da_match(m_consumo_fatt.group(2))
        unita = m_consumo_fatt.group(1).lower()
        msg = "Consumo Fatturato"
    elif m_std:
        consumo = _decimale_da_match(m_std.group(1))
        unita = m_std.group(2).lower()
        msg = "Standard"
    elif m_tot_fatt:
        consumo = _decimale_da_match(m_tot_fatt.group(1))
        unita_match = re.search(r"\b(?:kwh|smc|mc)\b", m_tot_fatt.group(2), re.IGNORECASE)
        unita = unita_match.group(0).lower() if unita_match else "?"
        msg = "Totale Consumo Fatturato"
    else:
        reg_fasce = re.compile(
            rf"\bF1\b.*?({_CONSUMO}).*?\bF2\b.*?({_CONSUMO}).*?\bF3\b.*?({_CONSUMO})",
            re.DOTALL | re.IGNORECASE)
        m_fasce = reg_fasce.search(testo)
        if m_fasce:
            consumo = sum((_decimale_da_match(fascia) for fascia in m_fasce.groups()), Decimal(0))
            unita = "kwh"
            msg = "Somma Fasce"
        if msg == "OK":
            msg = "N.D."

    if unita == "mc":
        unita = "smc"

    netto = val_lordo - val_rai if val_lordo is not None else None
    return {"lordo": val_lordo, "rai": val_rai, "netto": netto,
            "consumo": consumo, "unita": unita, "msg": msg}


def estrai_record_energia(testo, nome_file):
    """Costruisce la lista di BollettaEnergia da un testo PDF (1 o 2 record)."""
    data_obj, display = estrai_data_competenza(testo)
    records = []
    for dati in estrai_dati_bolletta(testo):
        avvisi = []
        if data_obj is None:
            avvisi.append("periodo non riconosciuto")
        if dati["lordo"] is None:
            avvisi.append("importo non trovato")
        if dati["consumo"] is None:
            avvisi.append("consumo non trovato")
        elif dati["unita"] == "?":
            avvisi.append("unità di consumo non riconosciuta")
        records.append(BollettaEnergia(
            data_sort=data_obj,
            display=display if display else nome_file,
            lordo=dati["lordo"], rai=dati["rai"], netto=dati["netto"],
            consumo=dati["consumo"], unita=dati["unita"], msg=dati["msg"],
            nome_file=nome_file, avvisi=avvisi,
        ))
    return records


def classifica_tipo(records):
    """Determina il tipo di bolletta ('Luce', 'Gas', 'Luce e Gas', 'Bollette')."""
    conta_kwh = sum(1 for r in records if r.unita == "kwh")
    conta_smc = sum(1 for r in records if r.unita in ("smc", "mc"))
    if conta_kwh > 0 and conta_smc > 0:
        return "Luce e Gas"
    if conta_kwh > conta_smc:
        return "Luce"
    if conta_smc > 0:
        return "Gas"
    return "Bollette"


def analizza_ats_testo(testo, nome_file):
    """Estrae un record BollettaAcqua dal testo di una bolletta ATS, o None."""
    if not testo:
        return None

    periodo_regex = re.search(
        r"Periodo\s+di\s+fatturazione\s*:\s*dal\s*(\d{2}/\d{2}/\d{4})\s*al\s*(\d{2}/\d{2}/\d{4})",
        testo, re.IGNORECASE)
    if not periodo_regex:
        return None

    try:
        d_inizio = datetime.strptime(periodo_regex.group(1), "%d/%m/%Y").date()
        d_fine = datetime.strptime(periodo_regex.group(2), "%d/%m/%Y").date()
    except ValueError:
        return None

    giorni = (d_fine - d_inizio).days + 1
    periodo_str = f"{d_inizio.strftime('%b')} - {d_fine.strftime('%b %Y')}"

    importo_regex = re.search(
        rf"(?:Totale\s+da\s+pagare|Totale\s+bolletta).*?({_IMPORTO})\s*(?:Euro\b|€)",
        testo, re.IGNORECASE | re.DOTALL)
    importo = _decimale_da_match(importo_regex.group(1)) if importo_regex else None

    consumo_regex = re.search(
        rf"Totale\s+Consumi\s+fatturati\s*[:.]?\s*({_CONSUMO})", testo, re.IGNORECASE)
    consumo = _decimale_da_match(consumo_regex.group(1)) if consumo_regex else None

    avvisi = []
    if giorni <= 0:
        avvisi.append("periodo non valido (giorni <= 0)")
    if importo is None:
        avvisi.append("importo non trovato")
    if consumo is None:
        avvisi.append("consumo non trovato")

    return BollettaAcqua(
        periodo=periodo_str,
        data_fine=d_fine,
        giorni=giorni if giorni > 0 else 0,
        importo=importo,
        mc=consumo,
        costo_die=importo / giorni if giorni > 0 and importo is not None else None,
        mc_die=consumo / giorni if giorni > 0 and consumo is not None else None,
        file=nome_file,
        avvisi=avvisi,
    )
