# BollettaChiara

Applicazione desktop che estrae importi, periodi e consumi dalle bollette PDF di luce, gas e acqua in formato ATS.
Mostra le voci in tabella, riepiloga costi e consumi e genera un report PDF.

## Installazione

Scarica il pacchetto da [GitHub Releases](https://github.com/enkas79/BollettaChiara/releases/latest).

| Sistema | Installer | Versione portatile |
| --- | --- | --- |
| Windows x64 | `BollettaChiara-Setup-*.exe` | `BollettaChiara_Portable_*_win64.zip` |
| Debian e Ubuntu amd64 | `bollettachiara_*_amd64.deb` | `BollettaChiara_Portable_*_linux_amd64.tar.gz` |

Su Windows esegui l'installer. Su Linux puoi installare il DEB con APT, dalla cartella in cui l'hai scaricato.

```bash
sudo apt install ./nome-del-pacchetto.deb
```

In modalità portatile estrai tutto l'archivio e avvia l'eseguibile dalla cartella estratta. Il file `portable.txt`
attiva la modalità. La sottocartella `data` contiene il log ed è la destinazione proposta per report e aggiornamenti.

## Uso

1. Apri **Luce / Gas** o **Acqua** e carica uno o più PDF con testo selezionabile.
2. Controlla i campi segnalati in tabella. Il simbolo `—` indica un valore mancante.
3. Usa **Salva Riepilogo PDF** per conservare i risultati. Le bollette caricate restano in memoria durante la sessione.

I consumi e i prezzi unitari di luce e gas sono separati in kWh e Smc. I grafici dell'energia raggruppano le voci per
mese di inizio periodo. La spesa media per voce usa gli importi disponibili. La proiezione annua dell'acqua usa
solo bollette con importo disponibile e periodo valido.

## Avvio dai sorgenti

Usa Python 3.11 o successivo. Esegui questi comandi dalla radice del repository con un ambiente virtuale attivo.

```bash
python -m pip install -e ".[gui,test]"
python main.py
```

## Sviluppo

```bash
python -m pytest -q
ruff check .
```

Installa Ruff nell'ambiente di sviluppo per eseguire il lint. Le linee guida del repository sono in [GEMINI.md](GEMINI.md).

La versione è in [version.txt](version.txt). Il [workflow di release](.github/workflows/release.yml) pubblica i pacchetti
Windows e Linux con tag `v<versione>` quando cambia `version.txt` o il workflow su `main`.
