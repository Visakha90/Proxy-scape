# deploy_worker.py — Run this on your VPS (not on Lovable)
import asyncio
import aiohttp
from concurrent.futures import ProcessPoolExecutor
import sqlite3
import time
import json
import requests
from datetime import datetime

# === CONFIG ===
TELEGRAM_BOT_TOKEN = "8954349028:AAGcKN0wF-3DjGBc3E9M-lpQ-2z4lt2Ba8I"
TELEGRAM_CHAT_ID = "8751865150"
DB_PATH = "proxies.db"
SOURCES = [
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt",
    "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",
    "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
    "https://raw.githubusercontent.com/jhao104/proxy_list/main/proxy_list.txt",
    "https://www.proxy-list.download/api/v1/get?type=http",
    "https://www.proxy-list.download/api/v1/get?type=https",
    "https://www.proxy-list.download/api/v1/get?type=socks4",
    "https://www.proxy-list.download/api/v1/get?type=socks5",
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http",
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=socks4",
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=socks5",
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=https",
    "https://www.us-proxy.org/",
    "https://free-proxy-list.net/",
    "https://sslproxies.org/",
    "https://www.proxynova.com/proxy-server-list/",
    "https://www.proxyscan.io/download?type=http",
    "https://www.proxyscan.io/download?type=socks4",
    "https://www.proxyscan.io/download?type=socks5",
    "https://www.geonode.com/free-proxy-list",
]

async def scrape_all():
    """Scrape all sources concurrently"""
    all_proxies = set()
    async with aiohttp.ClientSession() as session:
        tasks = []
        for source in SOURCES:
            tasks.append(scrape_source(session, source))
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, set):
                all_proxies.update(result)
    print(f"[+] Scraped {len(all_proxies)} unique proxies")
    return list(all_proxies)

async def scrape_source(session, url):
    """Scrape a single source"""
    proxies = set()
    try:
        async with session.get(url, timeout=10, ssl=False) as resp:
            if resp.status == 200:
                text = await resp.text()
                for line in text.split('\n'):
                    line = line.strip()
                    if ':' in line and not line.startswith('#') and not line.startswith('!'):
                        # Filter out non-proxy lines
                        parts = line.split(':')
                        if len(parts) == 2 and parts[0].count('.') == 3:
                            proxies.add(line)
    except:
        pass
    return proxies

def validate_proxy(proxy):
    """Validate a single proxy (runs in multiprocessing pool)"""
    try:
        start = time.time()
        proxies = {
            "http": f"http://{proxy}",
            "https": f"http://{proxy}"
        }
        resp = requests.get(
            "http://httpbin.org/ip",
            proxies=proxies,
            timeout=3
        )
        latency = time.time() - start
        if resp.status_code == 200:
            return (proxy, latency, True)
    except:
        pass
    return (proxy, 0, False)

def validate_batch(proxies_batch):
    """Validate batch of proxies using multiprocessing"""
    with ProcessPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(validate_proxy, proxies_batch))
    return results

def send_to_telegram(message):
    """Send message to Telegram"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        requests.post(url, json=data, timeout=5)
    except:
        pass

def send_proxies_telegram(proxies_list, count=10):
    """Send working proxies to Telegram"""
    message = "<b>🔥 Live Proxies (Auto-Send)</b>\n"
    message += f"<code>─────────── Updated: {datetime.now().strftime('%H:%M:%S')} ───────────</code>\n\n"
    for i, proxy in enumerate(proxies_list[:count], 1):
        message += f"{i}. <code>{proxy['proxy']}</code> ⚡{proxy['latency']}s\n"
    message += f"\n✅ Total working: {len(proxies_list)}"
    send_to_telegram(message)

# === MAIN LOOP ===
async def main():
    print("[*] ProxyStorm Worker Started")
    send_to_telegram("🚀 <b>ProxyStorm Started</b>\nAuto-scraping every 60 seconds")
    
    while True:
        cycle_start = time.time()
        print(f"\n[{datetime.now()}] Starting scrape cycle...")
        
        # Step 1: Scrape
        raw_proxies = await scrape_all()
        
        # Step 2: Validate (split into batches of 5000 for multiprocessing)
        working_proxies = []
        batch_size = 5000
        for i in range(0, len(raw_proxies), batch_size):
            batch = raw_proxies[i:i+batch_size]
            results = validate_batch(batch)
            for proxy, latency, alive in results:
                if alive:
                    working_proxies.append({"proxy": proxy, "latency": round(latency, 2)})
            print(f"  Progress: {min(i+batch_size, len(raw_proxies))}/{len(raw_proxies)} — Working: {len(working_proxies)}")
        
        # Step 3: Sort by latency
        working_proxies.sort(key=lambda x: x["latency"])
        
        # Step 4: Send to Telegram
        if working_proxies:
            send_proxies_telegram(working_proxies, count=10)
        else:
            send_to_telegram(f"⚠️ <b>No working proxies found</b> in this cycle ({len(raw_proxies)} scraped)")
        
        # Step 5: Summary
        cycle_time = time.time() - cycle_start
        summary = (
            f"📊 <b>Cycle Complete</b>\n"
            f"⏱ Duration: {cycle_time:.1f}s\n"
            f"🔍 Scraped: {len(raw_proxies):,}\n"
            f"✅ Working: {len(working_proxies):,}\n"
            f"❌ Failed: {len(raw_proxies) - len(working_proxies):,}\n"
            f"⚡ Avg Latency: {sum(p['latency'] for p in working_proxies[:100]) / max(len(working_proxies[:100]), 1):.2f}s"
        )
        send_to_telegram(summary)
        
        # Wait for next cycle (run every 60 seconds)
        elapsed = time.time() - cycle_start
        wait = max(0, 60 - elapsed)
        print(f"[*] Cycle done in {cycle_time:.1f}s. Next cycle in {wait:.1f}s")
        await asyncio.sleep(wait)

if __name__ == "__main__":
    asyncio.run(main())
