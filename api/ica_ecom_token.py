"""aws-waf-token för ICA:s ecom-plattform (`handlaprivatkund.ica.se`).

ICA:s AWS-WAF challengar de prissatta endpointsen (product-pages/bop) efter ~8 TOKENLÖSA anrop per IP.
En giltig `aws-waf-token`-cookie (som en browser får när den löser challengens JS på butikssidan) lyfter
det taket HELT - verifierat 150/150 anrop utan tak, från VM:ens egen IP, ingen proxy. Tokenen är på
DOMÄN-nivå: samma token funkar för ALLA butiker, man byter bara `basePath=/stores/{acct}`-cookien per
butik (se `ica_ecom._cookie_header`). Därför behövs ingen IP-rotation - bara en token som förnyas.

Vi löser challengen med en headless chromium via Playwright (lazy import - tung, valfri dep). Tokenen
cachas per process och förnyas vid TTL-utgång eller reaktivt när crawlen ser en 202 (= token utgången).
"""
import asyncio
import logging
import time

from . import config

log = logging.getLogger("matbutiker")

# UA som challengen löstes med MÅSTE matcha UA:t httpx sedan skickar (WAF binder token till UA).
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"

_TOKEN = {"jar": None, "ts": 0.0}
_lock = asyncio.Lock()


async def _solve():
    """Headless chromium -> butikssidan -> WAF-challengen löses av sidans JS -> cookie-jar (utan basePath,
    som sätts per butik). Höjer om ingen aws-waf-token kom (challengen olöst)."""
    from playwright.async_api import async_playwright  # lazy: tung dep, bara ecom-crawlen behöver den
    acct = config.ICA_ECOM_TOKEN_STORE
    async with async_playwright() as p:
        br = await p.chromium.launch(headless=True)
        try:
            ctx = await br.new_context(user_agent=UA)
            pg = await ctx.new_page()
            await pg.goto(f"https://handlaprivatkund.ica.se/stores/{acct}",
                          wait_until="domcontentloaded", timeout=60000)
            await pg.wait_for_timeout(9000)  # låt challengens JS köra klart
            cookies = await ctx.cookies()
        finally:
            await br.close()
    jar = {c["name"]: c["value"] for c in cookies}
    if not jar.get("aws-waf-token"):
        raise RuntimeError("ica_ecom_token: ingen aws-waf-token efter challenge")
    jar.pop("basePath", None)  # basePath sätts per butik av crawlen
    return jar


async def get_cookies():
    """Returnera cachad cookie-jar; lös challengen på nytt om tom eller TTL-utgången. Färskheten kollas
    INNE i låset, så när flera crawl-workers samtidigt ser en utgången token löser bara EN om - de övriga
    ser den nyss uppdaterade tokenen och återanvänder (ingen browser-storm)."""
    async with _lock:
        fresh = _TOKEN["jar"] and (time.monotonic() - _TOKEN["ts"] < config.ICA_ECOM_TOKEN_TTL)
        if not fresh:
            _TOKEN["jar"] = await _solve()
            _TOKEN["ts"] = time.monotonic()
            log.info("ica_ecom_token: ny aws-waf-token hämtad (%d cookies)", len(_TOKEN["jar"]))
        return _TOKEN["jar"]


async def refresh(stale_jar):
    """Reaktiv förnyelse när crawlen fått en 202 (token underkänd). Löser challengen om BARA om cachen
    fortfarande håller den token som fallerade (`stale_jar`) - har en annan worker redan förnyat returneras
    den nya utan ny browser-start. Undviker att N samtidiga 202:or startar N chromium."""
    async with _lock:
        if _TOKEN["jar"] is None or _TOKEN["jar"] is stale_jar:
            _TOKEN["jar"] = await _solve()
            _TOKEN["ts"] = time.monotonic()
            log.info("ica_ecom_token: token förnyad efter 202 (%d cookies)", len(_TOKEN["jar"]))
        return _TOKEN["jar"]


def seed_cookies(jar):
    """Testhook: injicera en färdig cookie-jar (t.ex. dumpad från en browser) så crawlen kan köras/testas
    utan att starta Playwright. Strippar basePath (sätts per butik)."""
    j = dict(jar)
    j.pop("basePath", None)
    _TOKEN["jar"] = j
    _TOKEN["ts"] = time.monotonic()
