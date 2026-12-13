#!/usr/bin/env python3
"""Print how big the world and the USA really are, from a regions.json (path or URL).

usage: size_report.py [regions.json or URL] [--brouter-de]
  --brouter-de  take routing sizes from brouter.de's own listing (all ~1,142 tiles), not only the tiles the
                catalogue already lists - useful while the catalogue's routing list is still incomplete."""
import json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import sizes, brouter_shards as bs

src = next((a for a in sys.argv[1:] if not a.startswith("--")),
           "https://github.com/renewinnovations1-hub/dailyflow-maps/releases/download/maps-latest/regions.json")
read = (lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=bs.UA), timeout=300).read()) if src.startswith("http") else (lambda p: open(p, "rb").read())
cat = json.loads(read(src))
if "--brouter-de" in sys.argv:
    html = urllib.request.urlopen(urllib.request.Request(bs.UPSTREAM, headers=bs.UA), timeout=120).read().decode()
    up = {a: int(b) for a, b in re.findall(r'href="([EW]\d+_[NS]\d+)\.rd5".*?(\d+)\s*$', html, re.M)}
    cat["brouter"] = {k: {"tile": k, "bytes": v} for k, v in up.items()}
    if any(not r.get("bboxes") for r in cat["regions"]):   # older catalogues: region outlines from Geofabrik
        gsrc = os.environ.get("GEOFABRIK_JSON", "https://download.geofabrik.de/index-v1.json")
        geo = {f["properties"]["id"].replace("/", "-"): f["geometry"] for f in json.loads(read(gsrc) if gsrc.startswith("http") == src.startswith("http") else
               (urllib.request.urlopen(urllib.request.Request(gsrc, headers=bs.UA), timeout=300).read() if gsrc.startswith("http") else open(gsrc, "rb").read()))["features"]}
        for r in cat["regions"]:
            if not r.get("bboxes") and r["id"] in geo:
                r["bboxes"] = bs.bboxes_of(geo[r["id"]])
    for r in cat["regions"]:
        if r.get("bboxes"):
            r["brouter"] = [t for t in bs.tiles_for_bboxes(r["bboxes"]) if t in up]
        r["brouter_bytes"] = sum(up.get(t, 0) for t in r.get("brouter", []))
t = sizes.totals(cat)
print("\n".join(sizes.summary_lines(t)))
