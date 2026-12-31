#!/bin/bash
# Cloud sustavi (ADR 0070): službeni IP rasponi pružatelja u
# lokalnu datoteku cloud-rasponi.json ({kod: [CIDR, ...]}),
# bez vanjskog API-ja po IP-u. Worker statistike domene čita je
# pri detekciji; ugrađeni Cloudflare rasponi pričuva su dok
# datoteke nema. Pružatelji bez objavljenih raspona (Akamai,
# Azure Front Door, Imperva, Sucuri, BunnyCDN) detektiraju se
# HTTP zaglavljima. Pokretanje mjesečno:
#   bash ops/preuzmi-cloud-raspone.sh [ciljni-direktorij]
set -euo pipefail
CILJ="${1:-/opt/praprod/geo}"
mkdir -p "$CILJ"
python3 - "$CILJ" <<'PY'
import json, os, sys, urllib.request

cilj = sys.argv[1]
rasponi = {}


def dohvati(url):
    zahtjev = urllib.request.Request(
        url, headers={"User-Agent": "PRAPROD"})
    with urllib.request.urlopen(zahtjev, timeout=30) as odgovor:
        return odgovor.read().decode("utf-8", "replace")


# Cloudflare: službeni popisi IPv4 i IPv6 raspona.
try:
    cf = []
    for url in ("https://www.cloudflare.com/ips-v4",
                "https://www.cloudflare.com/ips-v6"):
        cf += [r.strip() for r in dohvati(url).splitlines() if r.strip()]
    if cf:
        rasponi["cloudflare"] = cf
except Exception as greska:
    print(f"cloudflare rasponi nisu preuzeti: {greska}", file=sys.stderr)

# Fastly: službeni popis javnih IP raspona.
try:
    podaci = json.loads(dohvati("https://api.fastly.com/public-ip-list"))
    fastly = (podaci.get("addresses") or []) + \
        (podaci.get("ipv6_addresses") or [])
    if fastly:
        rasponi["fastly"] = fastly
except Exception as greska:
    print(f"fastly rasponi nisu preuzeti: {greska}", file=sys.stderr)

# Amazon CloudFront: službeni ip-ranges.json, usluga CLOUDFRONT.
try:
    podaci = json.loads(dohvati(
        "https://ip-ranges.amazonaws.com/ip-ranges.json"))
    cf_aws = [p["ip_prefix"] for p in podaci.get("prefixes", [])
              if p.get("service") == "CLOUDFRONT"]
    cf_aws += [p["ipv6_prefix"] for p in podaci.get("ipv6_prefixes", [])
               if p.get("service") == "CLOUDFRONT"]
    if cf_aws:
        rasponi["cloudfront"] = cf_aws
except Exception as greska:
    print(f"cloudfront rasponi nisu preuzeti: {greska}", file=sys.stderr)

if not rasponi:
    print("nijedan izvor raspona nije dostupan", file=sys.stderr)
    sys.exit(1)
putanja = os.path.join(cilj, "cloud-rasponi.json")
with open(putanja + ".tmp", "w", encoding="utf-8") as f:
    json.dump(rasponi, f, ensure_ascii=False, indent=1)
os.replace(putanja + ".tmp", putanja)
for kod, popis in sorted(rasponi.items()):
    print(f"{kod}: {len(popis)} raspona")
print(f"cloud rasponi: {putanja}")
PY
