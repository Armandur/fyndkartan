"""E2E-test av den token-baserade ICA ecom-crawlen.

Kör den RIKTIGA koden: ica_ecom_token hämtar en färsk aws-waf-token via headless chromium, sedan
crawlar crawl_all_ecom några butiker (relativ /api-path + per-butik basePath, VM:ens egen IP, ingen proxy).
Skriver till ica_ecom_prices + crawl_runs precis som nattjobbet. Kör:  .venv/bin/python scripts/test_ecom_token.py
"""
import asyncio
import sys
import time

sys.path.insert(0, ".")
from api import ica_ecom  # noqa: E402


async def main():
    t0 = time.time()
    st = await ica_ecom.crawl_all_ecom(cap=3)
    dt = int(time.time() - t0)
    print(f"\nRESULTAT ({dt}s): stores_ok={st['stores_ok']}/{st['total']} errors={st['errors']} "
          f"products={st['products']} mapped={st['mapped']} changes={st['changes']}")
    if st.get("last_error"):
        print("last_error:", st["last_error"])
    ok = st["stores_ok"] >= 1 and st["products"] > 100
    print("=> " + ("TOKEN-CRAWLEN FUNGERAR" if ok else "NÅGOT ÄR FEL - se last_error/loggen ovan"))


asyncio.run(main())
