"""Percorsi scrivibili di BollettaChiara in modalità portatile."""

import sys
from pathlib import Path


def cartella_portatile() -> Path | None:
    """Restituisce la cartella dati se portable.txt è accanto al programma."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    if (base / "portable.txt").is_file():
        return base / "data"
    return None


def destinazione_portatile(nome_file: str) -> str:
    """Propone la sottocartella data nei dialoghi di salvataggio."""
    cartella = cartella_portatile()
    return str(cartella / nome_file) if cartella is not None else nome_file
