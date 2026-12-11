"""Controllo aggiornamenti da GitHub Releases, fuori dal main thread.

Verifica l'ultima release via API GitHub, confronta con version.txt locale
e, se più recente, chiede conferma e scarica l'asset (in background).
Tutto il networking vive in QThread: il main thread riceve solo segnali.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any
from urllib.error import URLError

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QMessageBox, QProgressDialog, QWidget

from .percorsi import cartella_portatile, destinazione_portatile
from .versioni import confronta_versioni, leggi_versione_locale

log = logging.getLogger(__name__)

REPO = "enkas79/BollettaChiara"
API_ULTIMA_RELEASE = f"https://api.github.com/repos/{REPO}/releases/latest"
TIMEOUT = 15


class SegnaliUpdater(QObject):
    """Segnali emessi dai thread di verifica e download aggiornamenti."""

    nessun_aggiornamento = pyqtSignal(str)
    nuova_versione = pyqtSignal(str, str, str)
    errore = pyqtSignal(str)
    download_finito = pyqtSignal(str)
    progresso_download = pyqtSignal(int, int)


class VerificaAggiornamentoThread(QThread):
    """Interroga GitHub Releases API fuori dal main thread."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.segnali = SegnaliUpdater()

    def run(self) -> None:
        locale = leggi_versione_locale()
        try:
            req = urllib.request.Request(API_ULTIMA_RELEASE, headers={"Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                dati: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
        except (URLError, OSError, json.JSONDecodeError) as e:
            log.warning("Controllo aggiornamenti fallito: %s", e)
            self.segnali.errore.emit(str(e))
            return

        remota = str(dati.get("tag_name", "")).lstrip("v")
        if confronta_versioni(remota, locale or ""):
            changelog = str(dati.get("body", ""))[:2000]
            url_download = self._scegli_asset(dati.get("assets", []))
            self.segnali.nuova_versione.emit(remota, changelog, url_download or "")
        else:
            self.segnali.nessun_aggiornamento.emit(locale or "?")

    @staticmethod
    def _scegli_asset(assets: list[dict[str, Any]]) -> str:
        """Seleziona il pacchetto della piattaforma e del tipo di installazione."""
        portatile = cartella_portatile() is not None
        if sys.platform == "win32":
            estensione = "_win64.zip" if portatile else ".exe"
        elif sys.platform == "linux":
            estensione = "_linux_amd64.tar.gz" if portatile else ".deb"
        elif sys.platform == "darwin" and not portatile:
            estensione = ".dmg"
        else:
            return ""
        for asset in assets:
            nome = str(asset.get("name", ""))
            if nome.lower().endswith(estensione):
                return str(asset.get("browser_download_url", ""))
        return ""


class DownloadAggiornamentoThread(QThread):
    """Scarica un pacchetto di aggiornamento su file temporaneo con sostituzione atomica."""

    def __init__(self, url: str, destinazione: str | Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.url = url
        self.dest = Path(destinazione)
        self.temp_dest = self.dest.with_suffix(self.dest.suffix + ".part")
        self.segnali = SegnaliUpdater()
        self._annullato = False

    def run(self) -> None:
        try:
            req = urllib.request.Request(self.url)
            with urllib.request.urlopen(req, timeout=30) as resp:
                totale = int(resp.headers.get("Content-Length") or 0)
                letto = 0
                with open(self.temp_dest, "wb") as f:
                    while not self._annullato:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        letto += len(chunk)
                        self.segnali.progresso_download.emit(letto, totale)

            if self._annullato:
                self._rimuovi_temporaneo()
                return

            if totale > 0 and letto != totale:
                self._rimuovi_temporaneo()
                self.segnali.errore.emit(f"Download incompleto ({letto} di {totale} byte).")
                return

            os.replace(self.temp_dest, self.dest)
            self.segnali.download_finito.emit(str(self.dest))
        except (URLError, OSError) as e:
            log.warning("Download aggiornamento fallito: %s", e)
            self._rimuovi_temporaneo()
            self.segnali.errore.emit(str(e))

    def _rimuovi_temporaneo(self) -> None:
        try:
            if self.temp_dest.exists():
                self.temp_dest.unlink()
        except OSError:
            pass

    def annulla(self) -> None:
        """Richiede l'interruzione del download corrente."""
        self._annullato = True


def controlla_aggiornamenti(parent: QWidget | None, automatico: bool = False) -> VerificaAggiornamentoThread:
    """Avvia il controllo in background e collega i dialoghi al parent."""
    thread = VerificaAggiornamentoThread(parent)

    def _on_nuova(remota: str, changelog: str, url: str) -> None:
        testo = f"<p>È disponibile la versione <b>{remota}</b> (hai la {leggi_versione_locale()}).</p>"
        if changelog:
            testo += f"<p><b>Novità:</b><br>{changelog.replace(chr(10), '<br>')}</p>"
        if url:
            testo += "<p>Vuoi scaricare il nuovo pacchetto?</p>"
            box = QMessageBox(parent)
            box.setWindowTitle("Aggiornamento disponibile")
            box.setTextFormat(box.TextFormat.RichText)
            box.setText(testo)
            btn_si = box.addButton("Scarica", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Più tardi", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is btn_si:
                _scarica(parent, url, remota)
        else:
            QMessageBox.information(parent, "Aggiornamento disponibile", testo)

    def _on_ok(locale: str) -> None:
        if not automatico:
            QMessageBox.information(parent, "Aggiornamenti", f"Stai usando l'ultima versione ({locale}).")

    def _on_errore(msg: str) -> None:
        if not automatico:
            QMessageBox.warning(parent, "Aggiornamenti", f"Impossibile controllare gli aggiornamenti:\n{msg}")

    thread.segnali.nuova_versione.connect(_on_nuova)
    thread.segnali.nessun_aggiornamento.connect(_on_ok)
    thread.segnali.errore.connect(_on_errore)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return thread


def _scarica(parent: QWidget | None, url: str, versione: str) -> None:
    nome = url.rsplit("/", 1)[-1] or f"BollettaChiara-{versione}.bin"
    destinazione, _ = QFileDialog.getSaveFileName(parent, "Salva aggiornamento", destinazione_portatile(nome))
    if not destinazione:
        return
    thread = DownloadAggiornamentoThread(url, destinazione, parent)

    progresso = QProgressDialog("Download aggiornamento in corso…", "Annulla", 0, 0, parent)
    progresso.setWindowTitle("Download aggiornamento")
    progresso.setMinimumDuration(0)
    progresso.canceled.connect(thread.annulla)

    def _on_progresso(letto: int, totale: int) -> None:
        if totale > 0:
            progresso.setMaximum(totale)
            progresso.setValue(letto)
        else:
            progresso.setMaximum(0)

    def _on_fine(path: str) -> None:
        progresso.reset()
        if cartella_portatile() is not None:
            istruzioni = "Estrai l'archivio in una nuova cartella e trasferisci i tuoi file dalla cartella data."
        else:
            istruzioni = "Apri il pacchetto per aggiornare."
        QMessageBox.information(parent, "Download completato", f"Pacchetto salvato in:\n{path}\n\n{istruzioni}")

    def _on_errore(msg: str) -> None:
        progresso.reset()
        QMessageBox.warning(parent, "Download fallito", msg)

    thread.segnali.progresso_download.connect(_on_progresso)
    thread.segnali.download_finito.connect(_on_fine)
    thread.segnali.errore.connect(_on_errore)
    thread.finished.connect(thread.deleteLater)
    thread.start()
