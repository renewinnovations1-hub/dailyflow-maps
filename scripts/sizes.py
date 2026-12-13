"""How big the downloads really are, without counting anything twice.

Geofabrik's index has 521 "leaf" regions (nothing lists them as parent), but some of those leaves are extra
combined extracts that cover other leaves completely: US Midwest is the 12 Midwest states again, DACH is Germany's
states + Austria + Switzerland again, and so on. Adding up every row of regions.json therefore counts those areas
twice. Checked against Geofabrik's polygons on 2026-12-13 (shapely, geodesic area): each region below is >= 99.8%
covered by other leaf regions in the catalogue (britain-and-ireland 94.7%, us-south 90.2%, us-northeast 87.8%,
us-west 84.5%, sea 90.9% - the rest of their area is a sea buffer the state/country extracts leave out).

Routing tiles are 5x5 degrees and shared by every region that touches them, so they are counted once per tile.

Nothing here changes what the app downloads or shows. The totals go in regions.json under "totals" (the app's
FinderMapsCatalog.parse ignores unknown keys) and in the workflow's run summary."""

# Combined extracts that repeat other regions of the catalogue. Keep in step with Geofabrik's index; a new combined
# extract there is not detected automatically (see README, "How big is it").
COMPOSITES = {
    "us-midwest": "the 12 Midwest states",
    "us-northeast": "the 9 Northeast states",
    "us-south": "the 16 Southern states + DC",
    "us-west": "the 11 Western states (California as norcal + socal)",
    "dach": "Germany's states, Austria, Switzerland, Liechtenstein",
    "alps": "parts of France, Italy, Switzerland, Austria, Germany, Slovenia",
    "britain-and-ireland": "England's counties, Scotland, Wales, Ireland and Northern Ireland, Isle of Man",
    "great-britain": "England's counties, Scotland, Wales",
    "sea": "Indonesia's islands, Malaysia/Singapore/Brunei, Thailand, Vietnam, Philippines, Myanmar, Laos, Cambodia, East Timor",
    "south-africa-and-lesotho": "South Africa + Lesotho",
}

GB = 1e9


def is_us(r):
    p = r.get("parent") or ""
    return p == "us" or p.startswith("us/")


def _group_totals(rows, tiles):
    maps_all = sum(r.get("bytes", 0) for r in rows)
    real = [r for r in rows if r["id"] not in COMPOSITES]
    maps_real = sum(r.get("bytes", 0) for r in real)
    used = sorted({t for r in real for t in r.get("brouter", [])})
    routing = sum(tiles[t]["bytes"] for t in used if t in tiles)
    naive = sum(r.get("bytes", 0) + r.get("brouter_bytes", 0) for r in rows)
    return {
        "regions": len(rows), "composite_regions": len(rows) - len(real),
        "maps_bytes_every_row": maps_all,           # what adding up the list gives (counts combined extracts twice)
        "maps_bytes": maps_real,                     # every place once (combined extracts left out)
        "routing_tiles": len(used), "routing_bytes": routing,   # each 5x5 tile once
        "total_bytes": maps_real + routing,          # maps + directions, each place once
        "every_button_bytes": naive,                 # sum of every "Map + directions" button (tiles repeated)
    }


def totals(cat):
    regions, tiles = cat["regions"], cat.get("brouter", {})
    out = {"note": "maps_bytes / routing_bytes / total_bytes count every place once; *_every_row / every_button add up "
                   "the list as it is (combined extracts and shared routing tiles counted again). Ignored by the app.",
           "composites": sorted(r["id"] for r in regions if r["id"] in COMPOSITES),
           "world": _group_totals(regions, tiles),
           "united_states": _group_totals([r for r in regions if is_us(r)], tiles)}
    return out


def fmt(b):
    return f"{b / GB:.1f} GB" if b >= GB else f"{b / 1e6:.0f} MB"


def summary_lines(t):
    lines = ["| | Regions | Maps, every place once | Maps, adding up every row | Directions (each tile once) | Maps + directions |",
             "|---|---|---|---|---|---|"]
    for key, name in (("world", "World"), ("united_states", "United States")):
        g = t[key]
        lines.append(f"| {name} | {g['regions']} ({g['composite_regions']} combined) | {fmt(g['maps_bytes'])} | "
                     f"{fmt(g['maps_bytes_every_row'])} | {fmt(g['routing_bytes'])} ({g['routing_tiles']} tiles) | **{fmt(g['total_bytes'])}** |")
    lines.append("")
    lines.append("Combined extracts not counted again: " + ", ".join(t["composites"]))
    return lines


def mark(cat):
    """Adds "covers_other_regions": true to combined extracts (ignored by the app) and returns the totals."""
    for r in cat["regions"]:
        if r["id"] in COMPOSITES:
            r["covers_other_regions"] = True
        else:
            r.pop("covers_other_regions", None)
    cat["totals"] = totals(cat)
    return cat["totals"]
