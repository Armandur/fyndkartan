# Matbutiker - Unified Store & Offers API

Ett gemensamt API för sex svenska matbutikskedjor (ICA, Coop, Willys, Hemköp,
Lidl, City Gross): hittar butiker (med normaliserade veckoöppettider/taggar) och - för fyra
kedjor - de faktiska veckoerbjudandena, plus cross-chain prisjämförelse, produktsök
och EAN-produktinfo, och en webbkarta på OpenStreetMap.

- **Steg 1 (butiker):** klart - 6 kedjor. Spec: [`UNIFIED-API.md`](UNIFIED-API.md).
- **Steg 2 (erbjudanden):** byggt för ICA, Willys, Hemköp, Coop (Lidl kvar). Status + plan: [`ROADMAP.md`](ROADMAP.md).
- **API-kontrakt:** Pydantic-modeller i `api/schemas.py`, grupperat `/docs`.
- **Kodbasöversikt för utveckling:** [`CLAUDE.md`](CLAUDE.md).

## Stack

FastAPI + httpx. Datalager: **SQLite** (default, funkar direkt) eller **Postgres**
(för per-butik-pris/katalog-skalan i Steg 6, se [`DOCKER.md`](DOCKER.md)) - DB-oberoende
via SQLAlchemy Core. Frontend: Bootstrap 5 + Leaflet (OSM) med marker-clustering. Inga
byggsteg, allt laddas via CDN.

## Köra lokalt

### Snabbstart (bas: butiker + erbjudanden, SQLite)

```bash
uv sync
uv run uvicorn api.main:app --host 0.0.0.0 --port 8700
```

- **Ingen konfiguration krävs.** Kedje-nycklar (ICA-token, Coop, Lidl) auto-skrapas; `.env`
  är valfri (kopiera `.env.example` bara om du vill tvinga egna värden). Utan `DATABASE_URL`
  används en lokal SQLite-fil.
- Vid första start är cachen tom och en butikssynk startar i bakgrunden (badge uppe till
  höger visar status). Synka om manuellt med knappen eller `POST /v1/sync`.
- **Kart-appen är en inloggnings-vägg** - registrera ett konto i modalen (e-post + lösenord)
  för att se datan. Drift-/API-konsolen ligger separat på `/admin` (logga in med `ADMIN_EMAIL`
  / `ADMIN_PASSWORD`; lämnas lösenordet tomt genereras ett och loggas EN gång vid uppstart).

### Full variant (per-butik-pris, katalog, ICA ecom-pris)

Steg 6-datan (per-butik-hyllpris, prishistorik, katalog) förutsätter **Postgres** - sätt
`DATABASE_URL` (setup i [`DOCKER.md`](DOCKER.md), Postgres-sektionen).

**ICA:s ecom-priscrawl kräver dessutom en headless chromium** (löser ICA:s AWS-WAF-challenge
för en pris-token, se [`ICA-ECOM-API.md`](ICA-ECOM-API.md)):

```bash
uv run playwright install chromium
```

Utan den kraschar bara ecom-priscrawlen - resten av appen kör oberoende. **Ingen VPN/proxy
behövs**: crawlen kör från maskinens egen IP (token lyfter WAF-budgeten; ett tidigare
PIA-proxy-spår övergavs). Docker-imagen installerar chromium automatiskt (se `Dockerfile`).

Öppna `http://<host>:8700/`.

## API

| Endpoint | Beskrivning |
|----------|-------------|
| `GET /v1/stores` | Alla butiker. Filter: `chain`, `city`, `q`, `brand`, `features`, `has_offers` |
| `GET /v1/stores/near?lat=&lng=&radius_km=` | Geosökning (Haversine), sorterad på avstånd |
| `GET /v1/stores/{chain}/{store_id}` | Enskild butik |
| `GET /v1/stores/{chain}/{store_id}/offers` | Butikens erbjudanden (lazy, 6h cache; ICA/Willys/Hemköp/Coop) |
| `GET /v1/compare/near?lat=&lng=&radius_km=&min_chains=2` | Produkter (per EAN) på erbjudande hos >= N närliggande kedjor, jämfört på enhetspris (ICA, Coop, Willys, Hemköp) |
| `GET /v1/compare/stores?stores=chain:id,...` | Samma jämförelse men bland angivna butiker (favoriter) |
| `GET /v1/products/search?q=` | Sök produkter på namn (ur offers-cachen), EAN-grupperat |
| `GET /v1/products/by-category?category=` | Bläddra produkter i en kanonisk kategori |
| `GET /v1/products/{ean}` | EAN-produktinfo (ingredienser/näring/ursprung/allergener) |
| `GET /v1/products/{ean}/image?size=` | Produktbild per EAN (resizad, cachad) |
| `GET /v1/categories` | Kanonisk produktkategori-vokabulär |
| `GET /v1/chains` | Integrationsstatus + antal per kedja |
| `GET /docs` | OpenAPI-kontrakt (grupperat per domän) |
| `GET /admin` | API-konsol: översikt+synk, API-anrop, datakällor + egna API:er (utfällbara), taggar, kategorier, märkesvaror, API-nycklar |
| `POST /v1/auth/register\|login\|logout`, `GET /v1/auth/me` | Konton (e-post + lösenord, session-cookie) |
| `GET\|POST\|DELETE /v1/favorites` | Favoritbutiker knutna till kontot (inloggad); annars localStorage i klienten |
| `POST /v1/sync` | Starta omsynk (butiker) |
| `GET /v1/sync/status` | Synkstatus per kedja |

## Datakällor (verifierade 2026-05-31)

| Kedja | Metod | Auth | Erbjudande-länk |
|-------|-------|------|-----------------|
| ICA | `storeslist`-API | Bearer | ✅ direkt (`highlightUrls.offers.url`) |
| Coop | `proxy.api.coop.se` lista | subscription key | ✅ härledd (`dr.coop.se/butik/{ledger}`) |
| Willys | `/axfood/rest/store` | ingen | ✅ `flyerURL` |
| Hemköp | `/axfood/rest/store` | ingen | ✅ `/erbjudanden/{id}` |
| Lidl | Schwarz geo_box-svep | x-apikey | ❌ regionalt (steg 2) |

Totalt ~2682 butiker i cachen (ICA 1288, Coop 722, Lidl 212, Hemköp 206, Willys 254).

## Kända luckor (v1)

- **Lidl** har ingen erbjudande-länk per butik (erbjudanden är regionala,
  `offerRegion`/`zone` sparas i `native`) och erbjudande-adaptern är inte byggd än.
- **Produktsök/-bläddring** täcker bara butiker vars erbjudanden hämtats (lazy-cache),
  inte fulla sortiment. EAN för Willys/Hemköp resolvas via `ean_cache` (förvärmas i
  bakgrunden); ICA + Coop har EAN inline.

## Nycklar (självförnyande)

Ingen nyckel konfigureras manuellt - alla skrapas från kedjornas publika sidor:

| Kedja | Nyckel | Källa | Förnyelse |
|-------|--------|-------|-----------|
| ICA | `publicAccessToken` | `ica.se/e11/public-access-token` (JSON-API) | kortlivad ~1h, hämtas proaktivt + vid 401 |
| Coop (butiker) | `storeApiSubscriptionKey` | `coop.se/butiker-erbjudanden/` | statisk, skrapas vid 401 |
| Coop (erbjudanden) | `dkeKey` | `coop.se/butiker-erbjudanden/` | statisk, skrapas vid 401 |
| Lidl | `x-apikey` | `storesearch-frontend/base.js` | statisk, skrapas vid 401 |

Kod: `api/adapters/ica_token.py` och `api/adapters/keys.py`. (Obs: ICA-tokenet
ska hämtas från token-API:t, inte skrapas ur `/butiker/`-HTML:en - den är
CDN-cachad och kan ge ett redan utgånget token.)

## Erbjudanden (steg 2)

`GET /v1/stores/{chain}/{store_id}/offers` hämtar en butiks erbjudanden lazy
(första anropet hämtar live + skriver till `offers`-tabellen; därefter ur cache
i 6h, `?refresh=true` tvingar omhämtning). I v1 stöds **ICA**; övriga kedjor
returnerar tom lista + en `note`.

| Kedja | Erbjudande-källa | EAN | Status |
|-------|------------------|-----|--------|
| ICA | server-renderad `/erbjudanden/{butik}` (`weeklyOffers`) | ✅ inline | byggd |
| Willys | e-handel `/search/campaigns?storeId=` + `/axfood/rest/p/{code}` | ✅ via detalj | byggd |
| Hemköp | identisk Axfood-endpoint | ✅ via detalj | byggd |
| Coop | `external.api.coop.se/dke/offers/{ledger}` (offers-nyckel) | ✅ inline | byggd |
| Lidl | regionalt (`offerRegion`) | ? | kvar |

I v1 stöds **ICA, Willys, Hemköp, Coop**. Coop-erbjudandena bär `member_price`
(medlemspris) precis som Axfoods Klubbpris.

Se [`ROADMAP.md`](ROADMAP.md) för full status, datakällor per kedja och
matchningsplanen (EAN-nyckel + kategori/enhetspris-fallback).

## Arkitektur

Sync-jobbet kör alla butiks-adaptrar (`api/adapters/`), normaliserar till
`UnifiedStore` och cachar i SQLite. API:et läser alltid ur cachen, aldrig live
mot kedjorna. Lidl sveps via ett geo_box-rutnät; övriga fyra hämtar hela
beståndet i ett eller få anrop. Erbjudanden ligger i en separat `offers`-tabell
med egen lazy-cache (ej del av butikssynken). Butikssynken körs dessutom på
schema inifrån appen enligt `SYNC_CRON` (cron-uttryck, default dagligen 04:00).
