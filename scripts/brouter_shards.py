"""Shared rules for the BRouter rd5 mirror, used by mirror_brouter.py, build_maps.py and make_catalogue.py.

GitHub caps a release at 1,000 assets and the world has ~1,150 rd5 tiles, so the tiles are spread over several
releases, brouter-s0 .. brouter-s{N-1}. A tile's shard depends only on its name (sha256 of e.g. "E5_N45"), so it
never moves between runs as long as BROUTER_SHARDS stays the same. With 4 shards each release holds ~290 tiles.
"""
import hashlib, math, os, re, urllib.request

UPSTREAM = "https://brouter.de/brouter/segments4/"
UA = {"User-Agent": "dailyflow-maps (github.com/renewinnovations1-hub/dailyflow-maps)"}
SHARDS = int(os.environ.get("BROUTER_SHARDS", "4"))
MAX_ASSETS = 950            # our own ceiling per release; GitHub's hard cap is 1,000
TAG_PREFIX = "brouter-s"
TILE_RE = re.compile(r"^[EW]\d{1,3}_[NS]\d{1,2}$")


def shard_of(tile, shards=SHARDS):
    """Deterministic shard for a tile name ("E5_N45" or "E5_N45.rd5")."""
    t = tile[:-4] if tile.endswith(".rd5") else tile
    return int(hashlib.sha256(t.encode()).hexdigest()[:8], 16) % shards


def tag_for(tile, shards=SHARDS):
    return f"{TAG_PREFIX}{shard_of(tile, shards)}"


def upstream_tiles():
    """Tile names (without .rd5) currently published on brouter.de."""
    html = urllib.request.urlopen(urllib.request.Request(UPSTREAM, headers=UA), timeout=120).read().decode()
    names = sorted(set(re.findall(r'href="([EW]\d+_[NS]\d+)\.rd5"', html)))
    if len(names) < 500:
        raise SystemExit(f"brouter.de listing looks wrong: only {len(names)} tiles")
    return names


def tile_name(lon, lat):
    """South-west corner -> BRouter name, e.g. (5, 45) -> E5_N45 (covers lon 5..10, lat 45..50)."""
    return f"{'W' if lon < 0 else 'E'}{abs(lon)}_{'S' if lat < 0 else 'N'}{abs(lat)}"


def bboxes_of(geom):
    """One [west, south, east, north] per polygon of a (Multi)Polygon. Per polygon, not per region, so regions that
    Geofabrik splits at the antimeridian (Alaska, Fiji, New Zealand, Far East Russia...) do not ask for every tile
    between -180 and 180."""
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    out = []
    for poly in polys:
        xs = [p[0] for ring in poly for p in ring]; ys = [p[1] for ring in poly for p in ring]
        if xs:
            out.append([round(min(xs), 6), round(min(ys), 6), round(max(xs), 6), round(max(ys), 6)])
    return out


def tiles_for_bboxes(bboxes):
    """Every 5x5 degree tile any bbox touches, sorted. A degenerate (zero-width) box still gets its tile."""
    out = set()
    for w, s, e, n in bboxes:
        x0 = int(math.floor(w / 5) * 5); x1 = max(int(math.ceil(e / 5) * 5), x0 + 5)
        y0 = int(math.floor(s / 5) * 5); y1 = max(int(math.ceil(n / 5) * 5), y0 + 5)
        for lon in range(max(x0, -180), min(x1, 180), 5):
            for lat in range(max(y0, -90), min(y1, 90), 5):
                out.add(tile_name(lon, lat))
    return sorted(out)
