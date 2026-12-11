"""Entry point unificato di BollettaChiara: analizzatore bollette Luce/Gas/Acqua.

Riunisce l'analisi Luce/Gas e Acqua in un'unica interfaccia moderna con
tema chiaro/scuro ad alto contrasto, drag & drop e grafici integrati.
"""

from __future__ import annotations

import logging
import sys

from PyQt6.QtCore import QSettings, QSize
from PyQt6.QtGui import QAction, QActionGroup
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bollettachiara.about import mostra_guida, mostra_informazioni
from bollettachiara.percorsi import cartella_portatile
from bollettachiara.tab_acqua import AcquaTab
from bollettachiara.tab_energia import EnergiaTab
from bollettachiara.tema import (
    TEMA_CHIARO,
    TemaPalette,
    applica_tema,
    icona_app,
    icona_svg,
)
from bollettachiara.updater import controlla_aggiornamenti
from bollettachiara.versioni import leggi_versione_locale


def configura_logging() -> None:
    """Configura il logging su file (modalità portatile) o console."""
    opzioni: dict[str, str] = {}
    cartella = cartella_portatile()
    if cartella is not None:
        cartella.mkdir(parents=True, exist_ok=True)
        opzioni = {"filename": str(cartella / "BollettaChiara.log"), "encoding": "utf-8"}
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        **opzioni,
    )


class MainWindow(QMainWindow):
    """Finestra principale con header di navigazione, tema dinamico e schede."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BollettaChiara")
        self.setWindowIcon(icona_app(64))
        self.resize(1240, 780)
        self.setMinimumSize(940, 600)

        self._settings = QSettings("Enrico Martini", "BollettaChiara")
        self._palette: TemaPalette = TEMA_CHIARO
        self._azioni_tema: dict[str, QAction] = {}

        self._crea_menu()
        self._crea_ui()
        self._crea_status_bar()

        preferenza_salvata = str(self._settings.value("tema", "sistema"))
        if preferenza_salvata not in ("sistema", "chiaro", "scuro"):
            preferenza_salvata = "sistema"
        self.imposta_tema(preferenza_salvata)

    def _crea_menu(self) -> None:
        menu_bar = self.menuBar()
        if menu_bar is None:
            return

        menu_visualizza = menu_bar.addMenu("&Visualizza")
        if menu_visualizza is not None:
            menu_tema = menu_visualizza.addMenu("Tema")
            if menu_tema is not None:
                gruppo = QActionGroup(self)
                gruppo.setExclusive(True)
                for chiave, etichetta in (("sistema", "Sistema"), ("chiaro", "Chiaro"), ("scuro", "Scuro")):
                    azione = QAction(etichetta, self)
                    azione.setCheckable(True)
                    azione.triggered.connect(lambda _checked, c=chiave: self.imposta_tema(c))
                    gruppo.addAction(azione)
                    menu_tema.addAction(azione)
                    self._azioni_tema[chiave] = azione

        menu_aiuto = menu_bar.addMenu("&Aiuto")
        if menu_aiuto is not None:
            azione_info = menu_aiuto.addAction("Informazioni")
            if azione_info is not None:
                azione_info.triggered.connect(lambda: mostra_informazioni(self))

            azione_aggiornamenti = menu_aiuto.addAction("Controlla aggiornamenti")
            if azione_aggiornamenti is not None:
                azione_aggiornamenti.triggered.connect(lambda: controlla_aggiornamenti(self, automatico=False))

            azione_guida = menu_aiuto.addAction("Guida")
            if azione_guida is not None:
                azione_guida.triggered.connect(lambda: mostra_guida(self))

    def _crea_ui(self) -> None:
        root = QWidget()
        root.setObjectName("CentralRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("AppHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 12, 20, 12)
        header_layout.setSpacing(12)

        lbl_logo = QLabel()
        lbl_logo.setPixmap(icona_app(36).pixmap(36, 36))
        header_layout.addWidget(lbl_logo)

        titolo_box = QVBoxLayout()
        titolo_box.setSpacing(2)
        lbl_titolo = QLabel("BollettaChiara")
        lbl_titolo.setObjectName("AppTitle")
        lbl_sub = QLabel("Analisi bollette Luce, Gas e Acqua")
        lbl_sub.setObjectName("AppSubtitle")
        titolo_box.addWidget(lbl_titolo)
        titolo_box.addWidget(lbl_sub)
        header_layout.addLayout(titolo_box)

        header_layout.addStretch()

        nav_frame = QFrame()
        nav_frame.setObjectName("NavSwitch")
        nav_layout = QHBoxLayout(nav_frame)
        nav_layout.setContentsMargins(4, 4, 4, 4)
        nav_layout.setSpacing(4)

        self.btn_nav_energia = QPushButton("Luce / Gas")
        self.btn_nav_energia.setProperty("variant", "segmented")
        self.btn_nav_energia.setCheckable(True)
        self.btn_nav_energia.setChecked(True)
        self.btn_nav_energia.setIconSize(QSize(16, 16))

        self.btn_nav_acqua = QPushButton("Acqua")
        self.btn_nav_acqua.setProperty("variant", "segmented")
        self.btn_nav_acqua.setCheckable(True)
        self.btn_nav_acqua.setIconSize(QSize(16, 16))

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_group.addButton(self.btn_nav_energia, 0)
        self._nav_group.addButton(self.btn_nav_acqua, 1)
        self._nav_group.idClicked.connect(self._cambia_scheda)

        nav_layout.addWidget(self.btn_nav_energia)
        nav_layout.addWidget(self.btn_nav_acqua)
        header_layout.addWidget(nav_frame)

        root_layout.addWidget(header)

        self.stack_utenze = QStackedWidget()
        self.tab_energia = EnergiaTab(self)
        self.tab_acqua = AcquaTab(self)
        self.tab_energia.stato_cambiato.connect(self._aggiorna_stato)
        self.tab_acqua.stato_cambiato.connect(self._aggiorna_stato)

        self.stack_utenze.addWidget(self.tab_energia)
        self.stack_utenze.addWidget(self.tab_acqua)
        root_layout.addWidget(self.stack_utenze, stretch=1)

        self.setCentralWidget(root)

    def _crea_status_bar(self) -> None:
        status_bar = self.statusBar()
        if status_bar is None:
            return
        versione = leggi_versione_locale() or "?"
        self.lbl_meta_stato = QLabel(f"v{versione}")
        status_bar.addPermanentWidget(self.lbl_meta_stato)
        status_bar.showMessage("Pronto. Trascina i PDF o premi Carica per iniziare.")

    def _cambia_scheda(self, indice: int) -> None:
        self.stack_utenze.setCurrentIndex(indice)
        nome = "Luce / Gas" if indice == 0 else "Acqua"
        self._aggiorna_stato(f"Sezione attiva: {nome}")

    def _aggiorna_stato(self, messaggio: str) -> None:
        status_bar = self.statusBar()
        if status_bar is not None:
            status_bar.showMessage(messaggio, 8000)

    def imposta_tema(self, preferenza: str) -> None:
        """Applica il tema scelto e lo propaga a pulsanti, schede e grafici."""
        app = QApplication.instance()
        if isinstance(app, QApplication):
            self._palette = applica_tema(app, preferenza)
        self._settings.setValue("tema", preferenza)

        azione = self._azioni_tema.get(preferenza)
        if azione is not None:
            azione.setChecked(True)

        self.btn_nav_energia.setIcon(icona_svg("energia", self._palette.brand, 16))
        self.btn_nav_acqua.setIcon(icona_svg("acqua", self._palette.water, 16))

        self.tab_energia.applica_tema(self._palette)
        self.tab_acqua.applica_tema(self._palette)

        versione = leggi_versione_locale() or "?"
        if hasattr(self, "lbl_meta_stato"):
            self.lbl_meta_stato.setText(f"v{versione}  •  Tema: {self._palette.nome.capitalize()}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("BollettaChiara")
    app.setOrganizationName("Enrico Martini")
    try:
        configura_logging()
    except OSError as errore:
        QMessageBox.critical(None, "Modalità portatile", f"Impossibile scrivere nella cartella dati:\n{errore}")
        sys.exit(1)
    window = MainWindow()
    window.show()
    controlla_aggiornamenti(window, automatico=True)
    sys.exit(app.exec())
