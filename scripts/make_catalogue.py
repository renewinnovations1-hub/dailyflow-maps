#!/usr/bin/env python3
"""Merge shard outputs into regions.json, the catalogue the DailyFlow Finder reads."""
import datetime, glob, json, os, sys
parts, out = sys.argv[1], sys.argv[2]
repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/REPO")
base = f"https://github.com/{repo}/releases/download"
regions, tiles = [], {}
for p in glob.glob(os.path.join(parts, "**", "regions-*.json"), recursive=True):
    regions += json.load(open(p))
for p in glob.glob(os.path.join(parts, "**", "brouter-*.json"), recursive=True):
    for t in json.load(open(p)):
        t["url"] = f"{base}/brouter-latest/{t['file']}"
        tiles[t["tile"]] = t
for r in regions:
    r["url"] = f"{base}/maps-latest/{r['file']}"
    r["brouter"] = [t for t in r["brouter"] if t in tiles]
    r["brouter_bytes"] = sum(tiles[t]["bytes"] for t in r["brouter"])
json.dump({"version": 1, "built": datetime.date.today().isoformat(),
           "regions": sorted(regions, key=lambda r: r["id"]), "brouter": tiles},
          open(out, "w"), indent=1)
print(len(regions), "regions,", len(tiles), "routing tiles")
