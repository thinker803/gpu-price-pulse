# GPU Cloud Price Pulse: H100, H200, A100, L40S and RTX 4090 prices across GPU clouds

**Run it in one click on the Apify Store: https://apify.com/midlandsdigital/gpu-price-pulse**

**Live per-GPU-hour prices from several GPU clouds in one table, plus the cheapest provider for every GPU.**
Run it on a schedule to track the GPU price market, catch price drops and pick the cheapest place to train or serve.

GPU prices move fast. H100 rentals have swung several times in two years, and every cloud prices differently: on-demand,
spot, interruptible, secure, community. Today teams check each provider by hand or keep a spreadsheet. This Actor pulls
the numbers straight from each provider's own public pricing API and normalizes them to **USD per GPU per hour**.

## Who it's for
- **ML and infra teams** choosing where to train or run inference, and FinOps people watching a large GPU bill
- **GPU brokers, resellers and marketplaces** tracking competitor pricing
- **Analysts, investors and writers** following the AI compute market
- **Builders of price-alert bots, dashboards and newsletters**

## What you get
One row per **provider + GPU + pricing tier**, plus one **BEST PRICE** summary row per GPU.

| Field | What it is |
|---|---|
| `provider` | Vast.ai, RunPod, or `BEST PRICE (all providers)` |
| `gpu_model` | Normalized GPU model (H100, A100, RTX 4090, ...) |
| `tier` | on-demand, interruptible, secure on-demand, community spot, ... |
| `price_per_gpu_hour_min` / `_median` / `_max` | USD per GPU per hour |
| `offers_available` | How many GPUs are listed right now (marketplaces) |
| `gpu_memory_gb` | GPU memory |
| `regions` | Countries or regions offering it |
| `cheapest_provider` | (summary rows) the cheapest provider and tier |
| `cheapest_on_demand` | (summary rows) the cheapest non-interruptible option |
| `scraped_at` | When the price was read (UTC) |

### Sample summary row
```json
{
  "provider": "BEST PRICE (all providers)",
  "gpu_model": "H100",
  "tier": "summary",
  "price_per_gpu_hour_min": 1.69,
  "price_per_gpu_hour_median": 2.39,
  "cheapest_provider": "Vast.ai (interruptible)",
  "cheapest_on_demand": "Vast.ai $1.87/hr",
  "providers_compared": 2,
  "currency": "USD"
}
```
(Example values only; every run returns the prices that are live at run time.)

## How to use it
1. Pick the GPU models you care about (matching is loose, so `H100` covers SXM, PCIe and NVL).
2. Pick the providers.
3. Run it, or **schedule it hourly or daily**, and connect the dataset to Google Sheets, Slack, Zapier, Make or your own
   alerting through the Apify API.

## Input
- `gpuModels`: list of GPU models (default: H200, H100, A100, L40S, A6000, RTX 4090, RTX 3090, A10, L4)
- `providers`: `vast` (Vast.ai marketplace), `runpod` (RunPod secure, community and spot)
- `includeBestPriceSummary`: add the cross-provider best-price row per GPU (default on)
- `maxItems`: cap on output rows

## Pricing
Pay per result: you only pay for the price rows you get. A typical run returns 20 to 60 rows.

## FAQ
**Is this live data?** Yes. Every run reads the providers' public pricing at that moment.

**Why is a provider missing sometimes?** If a provider's pricing API is down or changes, the run skips it, says so in the
log and in the `RUN_SUMMARY` record, and still returns everyone else.

**Can you add more clouds?** Yes. More providers are being added; open an issue on the Actor page to request one.

## Legal
Uses only public pricing information that providers publish through their own public endpoints. No logins, no personal
data, no bypassing of any protection. Prices are informational; always confirm on the provider before you buy.
