# Kodgranskningar - matbutiker

Logg över genomförda kodgranskningar (nyast först). Varje granskning gjordes oberoende av Claude
(Opus 4.8) + Gemini CLI och vägdes sedan samman + verifierades mot koden. HTML-rapporter genereras
för läsning men tas bort efter hantering; den beständiga dokumentationen är här.

## 2026-08-01 - ICA ecom token-crawl + per-butik-pris-läsväg + sanity-skydd (självgranskning)

**Scope:** sessionens ändringar - `api/ica_ecom.py` + `api/ica_ecom_token.py` (token-baserad ecom-crawl,
ersatte PIA-proxy-spåret), `api/database/store_prices.py` (ICA-pris ur `ica_ecom_prices` i läsvägen +
`_norm_ecom_unit`), `api/database/stores.py` + `api/sync.py` (sanity-skydd i `replace_chain`). Granskning
av Claude (Opus 4.8) på egen kod - fokus på concurrency-kanter som produktionsnatten (348/348 ok) inte
tränade. **Fixar åtgärdade i commit `a988ba1`.**

Två medel-fynd, båda åtgärdade:

| # | Fynd | Åtgärd |
|---|------|--------|
| 1 | Reaktiv token-förnyelse (`get_cookies(force=True)`) löste WAF-challengen per 202 -> token-utgång mitt i crawlen ger N samtidiga workers N browser-starter (~N×15s) | Identitets-baserad `refresh(stale_jar)`: löser bara om cachen fortf. håller den fallerade token; annars återanvänds den nyss förnyade. TTL-vägen var redan skyddad (färskhet kollas inne i låset). |
| 2 | Misslyckad token-priming lät `finally` skriva crawl_run `ok, 0/0` -> helt misslyckad crawl såg tyst lyckad ut i konsolen | Fånga primingfelet, sätt `errors`/`last_error` -> `ok_med_fel` |

**Verifierat:** enhetstest - `refresh()` kör `_solve` 1 gång för 2 samtidiga stale-anrop (herden borta);
request-bygget (relativ `/api`-path, per-butik `basePath`, matchande UA) oförändrat.

**Avfärdat i självgranskningen (låg-allvar):** `_STORE_PACE`-pausen ligger inne i semaforen (avsiktlig
lastspridning). Read-vägen + sanity-skyddet: inga fynd (skip-vägen verifierad icke-destruktiv, TASK-670).

### Oberoende andra-granskning (Claude Opus, eget kontext, samma diff) - `5dab4cd`

Spawnad efteråt för att fånga det självgranskningen var partisk inför. Fyra fynd, tre åtgärdade + ett i backlog:

| # | Fynd | Utfall |
|---|------|--------|
| 1 | `store_prices_geo` valde GODTYCKLIGT (radordnings-beroende) pris vid dubbla artikelnr → samma EAN i samma butik. **CONFIRMED med data:** priser skiljer sig verkligen (butik 1003385/EAN 7318690503460: 24.95 vs 32.95). "Billigast nära mig" kunde ge fel/icke-deterministiskt pris. Skild från den kända `store_prices_for_ean`-dubbelräkningen (annat symptom). | **Fixat** `5dab4cd`: billigast per (butik, EAN); ICA läses enbart ur `ica_ecom_prices` (catalog-grenen på `chain='coop'`). Verifierat: fallet ger nu 24.95. |
| 2 | Token-`refresh`-fel sväljs + ingen cirkelbrytare: om `_solve` börjar fela mitt i crawlen behåller cachen samma jar-identitet → varje efterföljande 202 retar en ~15s chromium-start (serialiserat), och browser-felet döljs bakom "HTTP 202". CONFIRMED via kodspårning. | **Fixat** `5dab4cd`: 120s cooldown efter solve-fel (gammal jar returneras, anropet felar snabbt) + felet loggas explicit. Verifierat: 5 refresh efter fel → 1 `_solve`. |
| 3 | `recompute_store_aggregates` fortf. ICA-omedveten → `catalog_products.price_stores>0` men `price_min` NULL för 114360 ICA-produkter (bläddra-vyn visar "ingen prisdata" medan modalen nu visar pris). CONFIRMED. | **Backlog** (egen scope: tung aggregat-omräkning). |
| 4 | `_norm_ecom_unit`: `PER_METRE` var en död nyckel (verklig enhet `PER_1M`) → 13k rader onormaliserade. CONFIRMED. (Reviewerns kort-vs-lång-form-poäng avfärdad: mina former matchar Coops lagrade `kg/liter/styck`.) | **Fixat** `5dab4cd`: `PER_1M`→meter + `PER_WASH`/`PER_EATABLE_1KG`. |

Reviewern bekräftade dessutom att sanity-skyddet, token-identitets-racet och `_solve`-resurshanteringen (browser stängs i `finally`) är korrekta - inga fynd där.

## 2026-06-13 - Schemaläggning av ICA/Coop per-butik-priscrawl + omkörning

**Scope:** `api/store_crawl.py` (omkörnings-logik + AIMD-loop), `api/main.py` (`scheduled_crawl`),
`web/admin.js` (etiketter). **Åtgärdad i commit `ad9c06a`.**

**Utfall:** Inga kritiska eller medel-buggar. Den asynkrona AIMD-loopen och omkörnings-logiken
verifierades korrekt: inga race conditions (single-threaded asyncio, inga await mellan
räknar-muteringar), ingen dubbelräkning (`stores_ok + errors == total` utan breaker-abort),
omkörningen körs exakt en gång, circuit-breakern respekteras, gating på `len(tasks)` (ej
`cs["active"]`) som avsett.

Tre låg-allvarliga fynd, alla åtgärdade i samma commit:

| # | Fynd | Källa | Åtgärd |
|---|------|-------|--------|
| 1 | `web/admin.js` översiktskort visade kvar "Sortiment-crawl" medan inställningsfliken ändrats | Gemini (Claude missade) | Båda etiketterna nu "Pris-crawl (sortiment + ICA/Coop-butikspris)" |
| 2 | `retrying`-flaggan sattes i state/API men renderades inte -> omkörningsfas osynlig (`done`=100%, kunde se hängt ut) | Gemini implicerade, Claude bekräftade | Per-butik-crawlkortet visar badge "omkörning av felade butiker" |
| 3 | `last_error` nollställdes inte vid lyckad omkörning -> "ok"-körning kunde bära gammalt fel | Claude (Gemini missade) | `cs["last_error"]=None` när `failed` töms |

**Avfärdat (bekräftat avsiktligt/säkert):** `waf_streak` kan nå breakern snabbt vid samtidig
transient störning (avsett circuit-breaker-beteende); `done`=100% under omkörning är tekniskt
korrekt (löst av #2 via synlig retry-status).

**Samarbete:** Gemini var träffsäkert och konservativt här (0 falska positiva), till skillnad från
matstatistik-granskningen samma dag där Gemini gav 3 falska KRITISKT om "heltalsdivision" som
krävde schema-verifiering (alla pris-kolumner är `double precision`) för att avfärdas.
