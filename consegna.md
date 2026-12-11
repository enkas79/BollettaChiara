# Consegna BollettaChiara

## 1. A che punto siamo

La versione è `1.3.2`. Il nuovo `.github/workflows/release.yml` compila in parallelo Windows e Linux e pubblica l'installer EXE, il pacchetto DEB e i due archivi portatili su `v1.3.2`. Il vecchio workflow è stato rimosso con conferma dell'utente. Il branch `main` contiene le modifiche della release.

## 2. Cosa abbiamo deciso e perché

- I push su `main` avviano la release quando cambia `version.txt` o il workflow. È previsto anche l'avvio manuale.
- Un solo job pubblica i quattro asset. Le pubblicazioni dello stesso tag sono serializzate e un tag associato a un commit diverso richiede una nuova versione.
- `portable.txt` accanto all'eseguibile attiva `data` per il log e per il percorso predefinito di esportazioni e download. Le bollette caricate restano in memoria. L'app non genera backup automatici.
- Il pacchetto Linux usa l'SVG del progetto quando manca `icon.ico`. In assenza dell'ICO, l'installer Windows usa la propria icona predefinita.

## 3. Cosa manca

Sui runner GitHub Actions verificare la compilazione Inno Setup, il pacchetto DEB e la pubblicazione effettiva dei quattro asset. Il branch predefinito remoto è `master`. GitHub richiede che il workflow sia presente sul branch predefinito per renderlo disponibile all'avvio manuale.

## 4. Quali file leggere per primi

1. `.github/workflows/release.yml`
2. `version.txt`
3. `packaging/deb/DEBIAN/control`
4. `packaging/deb/usr/share/applications/bollettachiara.desktop`
5. `bollettachiara/percorsi.py`
6. `bollettachiara/versioni.py`
7. `bollettachiara/updater.py`

## 5. Cosa non rifare

Sono già stati confrontati il workflow allegato e le dipendenze in `requirements.txt`. Sono passati i 23 test, la validazione YAML e la verifica della sintassi Bash e PowerShell. Verificati anche la build PyInstaller Windows con Python 3.14, il suo avvio portatile, lo ZIP reale, il TAR.GZ con bundle simulato e la generazione di `setup_config.iss`.

Leggi prima consegna.md, poi .github/workflows/release.yml. Le decisioni in consegna.md sono già prese: non riaprirle. Riparti da: verifica della release sui runner GitHub Actions dopo il passaggio a main.
