# Consegna BollettaChiara

## 1. A che punto siamo

La versione locale `1.3.3` corregge il parsing, i riepiloghi e i grafici. Il README descrive installazione, modalità portatile, uso e sviluppo. L'ultima [release pubblica](https://github.com/enkas79/BollettaChiara/releases/tag/v1.3.2) è la `v1.3.2`. `main` è il branch predefinito.

## 2. Cosa abbiamo deciso e perché

- I push su `main` avviano la release quando cambia `version.txt` o il workflow. È previsto anche l'avvio manuale.
- Un solo job pubblica i quattro asset. Le pubblicazioni dello stesso tag sono serializzate e un tag associato a un commit diverso richiede una nuova versione.
- Installer e ZIP Windows partono dalla stessa cartella, così entrambi arrivano alla radice degli artefatti scaricati dal job di pubblicazione.
- `portable.txt` accanto all'eseguibile attiva `data` per il log e per il percorso predefinito di esportazioni e download. Le bollette caricate restano in memoria. L'app non genera backup automatici.
- Importi e consumi sono `Decimal`. I campi mancanti restano distinti dallo zero e i crediti conservano il segno.
- I riepiloghi distinguono kWh e Smc. I grafici dell'energia usano il mese di inizio periodo. La proiezione dell'acqua considera solo gli importi associati a periodi validi.

## 3. Cosa manca

1. Collegare i segnali prima di avviare i worker, implementare l'annullamento e distinguere PDF senza testo, formati sconosciuti e campi oltre la seconda pagina.
2. Proteggere i download con un file temporaneo, un controllo di dimensione e hash e la sostituzione atomica.
3. Decidere la distribuzione Linux minima supportata. Verificare le dipendenze XCB del DEB e l'avvio su una distro pulita. Aggiungere prove d'avvio dei pacchetti al workflow e allineare le dipendenze di sviluppo e release.
4. Valutare export CSV, correzione dei campi incerti, storico locale con deduplicazione e OCR locale opzionale.

## 4. Quali file leggere per primi

1. `bollettachiara/lavoratori.py`
2. `bollettachiara/common.py`
3. `bollettachiara/tab_energia.py`
4. `bollettachiara/tab_acqua.py`
5. `bollettachiara/updater.py`
6. `bollettachiara/parser.py`
7. `bollettachiara/statistiche.py`
8. `tests/test_statistiche.py`

## 5. Cosa non rifare

I 46 test e Ruff passano. La prova della GUI senza display ha verificato i grafici separati, il raggruppamento dei costi, la proiezione acqua e l'export di entrambi i PDF. I casi noti ancora aperti sono il completamento del worker prima della connessione dei segnali, il PDF senza testo scambiato per una stringa non vuota e il download troncato segnalato come completato. Il [log Linux della v1.3.2](https://github.com/enkas79/BollettaChiara/actions/runs/48753531183/job/149875113680) segnala `libxcb-shape.so.0`, `libxcb-icccm.so.4` e `libxcb-keysyms.so.1` mancanti durante il packaging.

Leggi prima consegna.md, poi bollettachiara/lavoratori.py. Le decisioni in consegna.md sono già prese: non riaprirle. Riparti da: collegare i segnali prima dell'avvio dei worker e rendere effettivo l'annullamento dell'importazione.
