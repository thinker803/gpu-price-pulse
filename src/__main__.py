"""GPU Cloud Price Pulse: live per-GPU-hour prices for H100, H200, A100, L40S, RTX 4090 and more across GPU clouds,
from each provider's own public pricing API (no logins, no scraping of protected pages). One row per provider + GPU +
pricing tier, plus a 'best price' summary row per GPU across all providers."""
import asyncio
import json
import statistics
from datetime import datetime, timezone

import httpx
from apify import Actor

UA = "Mozilla/5.0 (compatible; GPUPricePulse/1.0; +https://apify.com/midlandsdigital/gpu-price-pulse)"
FAMILIES = ["A100", "A10", "A40", "A4000", "A4500", "A5000", "A6000", "L40S", "L40", "L4", "H100", "H200", "B200",
            "RTX4090", "RTX4080", "RTX3090", "RTX3080", "RTX5090", "V100", "T4"]
DEFAULT_GPUS = ["H200", "H100", "A100", "L40S", "A6000", "RTX 4090", "RTX 3090", "A10", "L4"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def match_gpu(name, wanted):
    """'NVIDIA H100 80GB HBM3' / 'H100 SXM' -> 'H100'. Longest alias wins so 'A100' never swallows 'A10'."""
    n = (name or "").upper().replace("GEFORCE", "").replace("NVIDIA", "").replace("_", " ")
    best = None
    for w in wanted:
        key = w.upper().replace("RTX ", "RTX").replace(" ", "")
        flat = n.replace("RTX ", "RTX").replace(" ", "").replace("-", "")
        if key in flat:
            # don't let 'A10' match 'A100', or 'L4' match 'L40S'
            i = flat.find(key)
            nxt = flat[i + len(key): i + len(key) + 1]
            if nxt and any(f != key and f.startswith(key + nxt) for f in FAMILIES):
                continue
            if not best or len(key) > len(best[1]):
                best = (w, key)
    return best[0] if best else None


def summarize(provider, gpu, tier, prices, offers, regions, mem, source_url, extra=None):
    prices = sorted(p for p in prices if p and p > 0)
    if not prices:
        return None
    row = {"provider": provider, "gpu_model": gpu, "tier": tier,
           "price_per_gpu_hour_min": round(prices[0], 4),
           "price_per_gpu_hour_median": round(statistics.median(prices), 4),
           "price_per_gpu_hour_max": round(prices[-1], 4),
           "offers_available": offers, "gpu_memory_gb": mem, "regions": sorted(regions)[:15],
           "currency": "USD", "source_url": source_url, "scraped_at": now()}
    if extra:
        row.update(extra)
    return row


VAST_NAMES = {"H200": ["H200", "H200 NVL"], "H100": ["H100 SXM", "H100 PCIE", "H100 NVL"],
              "A100": ["A100 SXM4", "A100 PCIE", "A100X", "A100 SXM"], "L40S": ["L40S"], "L40": ["L40"],
              "A6000": ["RTX A6000"], "RTX 4090": ["RTX 4090"], "RTX 3090": ["RTX 3090"], "RTX 5090": ["RTX 5090"],
              "A10": ["A10"], "L4": ["L4"], "A40": ["A40"], "V100": ["Tesla V100"], "B200": ["B200"]}


async def vast(client, gpus, log):
    """Vast.ai marketplace search (public endpoint): rentable offers per GPU model, priced per GPU-hour."""
    rows = []
    for g in gpus:
        names = VAST_NAMES.get(g) or [g]
        for tier, typ in (("on-demand", "on-demand"), ("interruptible", "bid")):
            q = {"rentable": {"eq": True}, "gpu_name": {"in": names}, "type": typ, "order": [["dph_total", "asc"]]}
            r = await client.get("https://console.vast.ai/api/v0/bundles/", params={"q": json.dumps(q)})
            r.raise_for_status()
            offers = r.json().get("offers") or []
            b = {"p": [], "n": 0, "reg": set(), "mem": None, "rel": []}
            for o in offers:
                if match_gpu(o.get("gpu_name"), [g]) != g:
                    continue
                n = max(1, int(o.get("num_gpus") or 1))
                price = o.get("min_bid") if typ == "bid" else o.get("dph_total")
                if not price:
                    continue
                b["p"].append(float(price) / n)
                b["n"] += n
                if o.get("geolocation"):
                    b["reg"].add(str(o["geolocation"]).split(",")[-1].strip())
                if o.get("gpu_ram"):
                    b["mem"] = round(float(o["gpu_ram"]) / 1024)
                if o.get("reliability2") is not None:
                    b["rel"].append(float(o["reliability2"]))
            log.info(f"Vast.ai {g} {tier}: {len(b['p'])} offers")
            row = summarize("Vast.ai", g, tier, b["p"], b["n"], b["reg"], b["mem"], "https://vast.ai/pricing",
                            {"avg_host_reliability": round(sum(b["rel"]) / len(b["rel"]), 4) if b["rel"] else None})
            if row:
                rows.append(row)
            await asyncio.sleep(0.4)
    return rows


async def runpod(client, gpus, log):
    """RunPod public GPU type catalog (GraphQL): secure / community / spot prices per GPU type."""
    q = ("query { gpuTypes { id displayName memoryInGb securePrice communityPrice secureSpotPrice communitySpotPrice } }")
    r = await client.post("https://api.runpod.io/graphql", json={"query": q})
    r.raise_for_status()
    types = ((r.json().get("data") or {}).get("gpuTypes")) or []
    log.info(f"RunPod: {len(types)} GPU types")
    rows = []
    for t in types:
        g = match_gpu(t.get("displayName") or t.get("id"), gpus)
        if not g:
            continue
        for tier, key in (("secure on-demand", "securePrice"), ("community on-demand", "communityPrice"),
                          ("secure spot", "secureSpotPrice"), ("community spot", "communitySpotPrice")):
            v = t.get(key)
            if v:
                row = summarize("RunPod", g, tier, [float(v)], None, [], t.get("memoryInGb"), "https://www.runpod.io/pricing",
                                {"provider_gpu_name": t.get("displayName")})
                if row:
                    rows.append(row)
    return rows


PROVIDERS = {"vast": vast, "runpod": runpod}


async def main():
    async with Actor:
        inp = await Actor.get_input() or {}
        gpus = [str(g).strip() for g in (inp.get("gpuModels") or DEFAULT_GPUS) if str(g).strip()]
        chosen = [p for p in (inp.get("providers") or list(PROVIDERS)) if p in PROVIDERS]
        max_items = int(inp.get("maxItems") or 200)
        include_best = inp.get("includeBestPriceSummary", True)
        rows, errors = [], []
        async with httpx.AsyncClient(timeout=45, headers={"User-Agent": UA, "Accept": "application/json"},
                                     follow_redirects=True) as client:
            for name in chosen:
                for attempt in range(3):
                    try:
                        got = await PROVIDERS[name](client, gpus, Actor.log)
                        rows += got
                        break
                    except Exception as e:
                        if attempt == 2:
                            errors.append(f"{name}: {str(e)[:200]}")
                            Actor.log.warning(f"{name} skipped: {e}")
                        else:
                            await asyncio.sleep(2 * (attempt + 1))
        if include_best:
            for g in gpus:
                mine = [r for r in rows if r["gpu_model"] == g]
                if not mine:
                    continue
                cheapest = min(mine, key=lambda r: r["price_per_gpu_hour_min"])
                od = [r for r in mine if "spot" not in r["tier"] and "interruptible" not in r["tier"]]
                cod = min(od, key=lambda r: r["price_per_gpu_hour_min"]) if od else None
                rows.append({"provider": "BEST PRICE (all providers)", "gpu_model": g, "tier": "summary",
                             "price_per_gpu_hour_min": cheapest["price_per_gpu_hour_min"],
                             "price_per_gpu_hour_median": round(statistics.median(r["price_per_gpu_hour_median"] for r in mine), 4),
                             "price_per_gpu_hour_max": max(r["price_per_gpu_hour_max"] for r in mine),
                             "cheapest_provider": f"{cheapest['provider']} ({cheapest['tier']})",
                             "cheapest_on_demand": (f"{cod['provider']} ${cod['price_per_gpu_hour_min']}/hr" if cod else None),
                             "providers_compared": len({r["provider"] for r in mine}),
                             "offers_available": sum(r.get("offers_available") or 0 for r in mine) or None,
                             "currency": "USD", "source_url": None, "scraped_at": now()})
        rows = rows[:max_items]
        for row in rows:
            await Actor.push_data(row)
            try:
                await Actor.charge(event_name="result-item")
            except Exception:
                pass
        await Actor.set_value("RUN_SUMMARY", {"rows": len(rows), "providers": chosen, "gpus": gpus, "errors": errors})
        Actor.log.info(f"Done: {len(rows)} price rows" + (f"; skipped: {errors}" if errors else ""))


if __name__ == "__main__":
    asyncio.run(main())
