"""Worker su QThreadPool per eseguire il parsing PDF fuori dal main thread.

Il parsing con pdfplumber su PDF multipagina può bloccare la GUI: qui vive
in un QRunnable, supporta l'annullamento cooperativo e comunica i risultati
tramite segnali PyQt6 collegabili prima dell'avvio.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

from . import parser
from .common import estrai_testo

log = logging.getLogger(__name__)

TipoUtenza = Literal["energia", "acqua"]


class SegnaliParsing(QObject):
    """Segnali emessi dal worker di parsing verso il main thread."""

    progresso = pyqtSignal(int, int, str)
    finito = pyqtSignal(list, list, bool)
    errore = pyqtSignal(str)


class WorkerParsingBase(QRunnable):
    """Base comune per worker PDF con supporto a cancellazione cooperativa."""

    def __init__(
        self,
        file_paths: Sequence[str | Path],
        segnali: SegnaliParsing | None = None,
    ) -> None:
        super().__init__()
        self.file_paths: list[Path] = [Path(p) for p in file_paths]
        self.segnali: SegnaliParsing = segnali or SegnaliParsing()
        self._annulla_event = threading.Event()

    def richiedi_annullamento(self) -> None:
        """Segnala al worker di interrompere l'elaborazione al prossimo file."""
        self._annulla_event.set()

    @property
    def annullato(self) -> bool:
        """Indica se è stato richiesto l'annullamento."""
        return self._annulla_event.is_set()


class WorkerEnergia(WorkerParsingBase):
    """Analizza una lista di PDF bollette Luce/Gas in background."""

    def run(self) -> None:
        records: list[parser.BollettaEnergia] = []
        saltati: list[str] = []
        totale = len(self.file_paths)
        for i, path in enumerate(self.file_paths, start=1):
            if self.annullato:
                break
            self.segnali.progresso.emit(i, totale, path.name)
            try:
                testo = estrai_testo(str(path))
            except Exception as e:
                log.warning("PDF non leggibile %s: %s", path, e)
                saltati.append(f"{path.name} ({e})")
                continue
            if not testo.strip():
                saltati.append(f"{path.name} (PDF senza testo selezionabile)")
                continue
            records.extend(parser.estrai_record_energia(testo, path.name))
        self.segnali.finito.emit(records, saltati, self.annullato)


class WorkerAcqua(WorkerParsingBase):
    """Analizza una lista di PDF bollette ATS in background."""

    def run(self) -> None:
        records: list[parser.BollettaAcqua] = []
        saltati: list[str] = []
        totale = len(self.file_paths)
        for i, path in enumerate(self.file_paths, start=1):
            if self.annullato:
                break
            self.segnali.progresso.emit(i, totale, path.name)
            try:
                testo = estrai_testo(str(path), max_pagine=3)
            except Exception as e:
                log.warning("PDF non leggibile %s: %s", path, e)
                saltati.append(f"{path.name} ({e})")
                continue
            if not testo.strip():
                saltati.append(f"{path.name} (PDF senza testo selezionabile)")
                continue
            rec = parser.analizza_ats_testo(testo, path.name)
            if rec is None:
                saltati.append(f"{path.name} (formato non riconosciuto)")
            else:
                records.append(rec)
        self.segnali.finito.emit(records, saltati, self.annullato)


def crea_worker_parsing(
    tipo: TipoUtenza,
    file_paths: Sequence[str | Path],
    segnali: SegnaliParsing | None = None,
) -> WorkerParsingBase:
    """Istanzia il worker senza avviarlo, così i segnali vanno connessi prima dello start."""
    cls = WorkerEnergia if tipo == "energia" else WorkerAcqua
    return cls(file_paths, segnali)


def avvia_worker(worker: QRunnable) -> None:
    """Avvia un worker già configurato e connesso sul QThreadPool globale."""
    QThreadPool.globalInstance().start(worker)


def avvia_parsing(
    tipo: TipoUtenza,
    file_paths: Sequence[str | Path],
    segnali: SegnaliParsing | None = None,
) -> SegnaliParsing:
    """Avvia il worker sul QThreadPool globale. Ritorna i segnali usati."""
    worker = crea_worker_parsing(tipo, file_paths, segnali)
    avvia_worker(worker)
    return worker.segnali
