# SpiceBot — botul echipei pentru The Spice Rush (HackITall 2026)

Tot ce produce echipa stă în acest director. Restul repository-ului (`README.md`, `docs/`, `game-server/`, `playbot/`, `player-console/`, `map-renderer/`) este materialul organizatorilor, păstrat nemodificat și sincronizabil din remote-ul `upstream`.

## Stadiu

| Fază | Stare |
|---|---|
| 1. Cercetare și înțelegere | Încheiată: reguli extrase din manual, slide-uri și cod, validate pe serverul local. |
| 2. Mediu și arhitectură | Încheiată: mediu reproductibil, configurare stratificată, client REST și flux SSE robuste, verificare înainte de rundă. |
| 3. Simulator și adversari | Neîncepută. Există doar portarea de referință a tick-ului, folosită la validare. |
| 4–6. Strategie, optimizare, producție | Neîncepute. |

**Botul nu joacă încă.** Există infrastructura de comunicare și verificare; nu există logică de licitație, preț sau aprovizionare. [STRATEGY.md](docs/STRATEGY.md) conține doar oportunități de validat.

## Pornire rapidă

Necesită [`uv`](https://docs.astral.sh/uv/); Python 3.12 și dependențele fixate în `uv.lock` sunt instalate de el.

```bash
./scripts/setup.sh
```

Scriptul creează mediul virtual, copiază `.env.example` în `.env` și validează configurarea. Completează în `.env` profilul, URL-ul serverului și cheia echipei, apoi:

```bash
make check-config
```

```bash
make test
```

```bash
make smoke
```

`make smoke` este o verificare doar-citire a serverului configurat: cheie acceptată, faza curentă, dimensiunea hărții, latență, decalaj de ceas, flux de evenimente. Nu o rula cât timp botul e conectat cu aceeași cheie (sau folosește `uv run spicebot smoke --no-stream`): un al doilea stream îl închide pe primul.

## Configurare

| Ce | Unde |
|---|---|
| Toate valorile implicite | `config/defaults.toml` |
| Diferențe pe mediu (`development`, `simulation`, `demo`, `production`) | `config/profiles/<profil>.toml` |
| URL, cheie, profil | `.env` (ignorat de git) sau variabile `SPICEBOT_*` |
| Orice altă setare, punctual | `SPICEBOT_<SECȚIUNE>__<CHEIE>=valoare` sau `--set secțiune.cheie=valoare` |
| Valori anunțate de organizatori | secțiunea `[overrides]` (de exemplu `SPICEBOT_OVERRIDES__PLAYING_TICKS=1800`) |

Trecerea de la serverul local la cel de concurs înseamnă doar `SPICEBOT_PROFILE=production`, `SPICEBOT_URL` și `SPICEBOT_API_KEY`. Detalii în [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Documentație

| Fișier | Conținut |
|---|---|
| [docs/GAME_RULES.md](docs/GAME_RULES.md) | Reguli, formule și mecanici, fiecare cu sursa și statutul. |
| [docs/API_ANALYSIS.md](docs/API_ANALYSIS.md) | Endpoint-uri, forme de răspuns, coduri de eroare, limite de trafic, SSE, concurență. |
| [docs/EDGE_CASES.md](docs/EDGE_CASES.md) | Situații-limită și cum vor fi tratate. |
| [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) | Fapte confirmate, deducții, ipoteze de validat, contradicții între surse. |
| [docs/QUESTIONS.md](docs/QUESTIONS.md) | Întrebări pentru organizatori și pentru echipă, pe priorități. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Componente, configurare, politica de reîncercări, ce e implementat și ce e planificat. |
| [docs/STRATEGY.md](docs/STRATEGY.md) | Oportunități și riscuri strategice identificate (preliminar). |
| [docs/FINANCIAL_STRATEGY.md](docs/FINANCIAL_STRATEGY.md) | Fluxul de numerar, costul real al aprovizionării, capital de lucru. |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | Jurnalul experimentelor rulate, cu limitările lor. |

Urmează, în fazele următoare: `SIMULATION.md`, `BENCHMARKS.md`, `PRODUCTION_CHECKLIST.md`.

## Serverul local al organizatorilor

Necesită un JDK ≥ 25 și Maven ≥ 3.9 (verificat cu OpenJDK 27 și Maven 3.10 din Homebrew).

```bash
make server
```

Serverul ascultă pe `http://127.0.0.1:8080`; cheile demo și secretul de administrare local sunt în README-ul organizatorilor. Fiecare repornire șterge baza de date din memorie.

Cu serverul pornit, testul cap-coadă joacă un meci scurt complet prin clientul nostru:

```bash
make test-integration
```

## Experimentele din Faza 1

Scripturile din `experiments/phase1/` folosesc doar biblioteca standard și vorbesc exclusiv cu serverul local; comenzile sunt în [EXPERIMENTS.md](docs/EXPERIMENTS.md).

## Sincronizarea cu materialul organizatorilor

```bash
git fetch upstream
```

```bash
git merge upstream/main
```

Push-ul către `upstream` este dezactivat local; `origin` este repository-ul privat al echipei, iar munca echipei stă pe branch-ul `spicebot`.
