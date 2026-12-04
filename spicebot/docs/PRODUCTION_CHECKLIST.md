# Lista de verificare pentru ziua concursului

**Statut: preliminară.** Acoperă ce există în cod acum. Se completează după simulator, calibrare și testele de stres. Nimic de aici nu a fost exersat pe serverul de producție.

## Cu o zi înainte

- [ ] `git pull` pe branch-ul `spicebot`; `./scripts/setup.sh` rulează fără erori pe laptopul de concurs.
- [ ] `make test` trece. Cu serverul local pornit, trece și `make test-integration`.
- [ ] Un meci local complet cu `experiments/local_match.py` se termină cu „termene ratate: 0” și „acțiuni respinse: 0”.
- [ ] `git fetch upstream` nu aduce modificări ale serverului. Dacă aduce: reluat testul „golden” și testele de integrare pe serverul nou.
- [ ] Laptopul rămâne alimentat și nu intră în repaus (setări de energie).

## Dimineața, după ce primim URL-ul și cheia

- [ ] În `.env`: `SPICEBOT_PROFILE=production`, `SPICEBOT_URL=<url>`, `SPICEBOT_API_KEY=<cheie>`. Cheia nu se scrie în niciun alt fișier.
- [ ] Valorile anunțate de organizatori merg în `[overrides]` (de exemplu `SPICEBOT_OVERRIDES__PLAYING_TICKS=…`). Doar ce a fost confirmat explicit.
- [ ] `make check-config` afișează configurarea așteptată, cu cheia mascată.
- [ ] `make smoke` raportează `"ok": true`. De notat din raport: faza, numărul de magazine și de echipe, `stores_per_team_slot`, `zone_membership_available`, latența p95 și incertitudinea ceasului.
- [ ] Dacă `stores_per_team_slot` este sub 1: nu ajung magazine pentru toți, deci regula „nu rămâne fără magazin” contează în această rundă.

## Înaintea fiecărei runde

- [ ] Un singur proces folosește cheia echipei, pe o singură mașină. Nicio consolă de jucător deschisă cu aceeași cheie și niciun `make smoke` cât timp botul rulează: un al doilea stream îl închide pe al botului (E10). Pe aceeași mașină, a doua pornire este refuzată (cod de ieșire 3); de pe altă mașină apare în log `stream_contested`.
- [ ] `uv run spicebot run` pornit **în LOBBY**, înainte de licitație. În log trebuie să apară `identified`, `world_discovered`, `stream_connected`, `clock_calibrated`.
- [ ] Jurnalul și logul rundei se scriu în `var/` (`var/journal/`, `var/logs/`).

## În timpul rundei

- Nu se intervine. Botul se resincronizează singur după o deconectare.
- De urmărit în log: `store_won` (cel puțin unul), `playing_started`, `game_length_inferred`; apoi lipsa mesajelor `order_rejected`, `order_uncertain`, `tick_watchdog`, `stream_disconnected`.
- Dacă procesul moare: se repornește cu aceeași comandă (`uv run spicebot run`). Starea se reface din server; contractele și stocul vin în instantaneul de pe stream. Exersat pe serverul local, în licitație și în joc (E10).
- Dacă repornirea este refuzată cu „another bot is already running”: procesul vechi încă trăiește. Se oprește acela (`pkill -f "spicebot run"`), apoi se repornește. `--no-instance-lock` doar dacă e sigur că nu mai rulează nimic.
- `deciding_without_stream` în log înseamnă că stream-ul tace și botul ajustează doar prețurile din ce citește prin polling; comenzile se reiau singure când revine stream-ul.

## După rundă

- [ ] De salvat scorul și rezultatul din `game_finished` și fișierele din `var/`.
- [ ] De verificat contoarele de la `bot_stopped`: `deadlines_missed`, `actions_rejected`, `uncertain_writes`, `agent_errors`.
- [ ] Orice schimbare de cod între runde trece prin `make test` înainte de repornire.
- [ ] Botul lăsat pornit așteaptă singur lobby-ul următor (`lifecycle.forever = true`). După o schimbare de cod trebuie repornit.

## Ce lipsește încă din această listă

Comportamentul la latență mare și la erori de rețea, parametri de strategie calibrați, procedura pentru cazul în care serverul de producție diferă de cel din repository.
