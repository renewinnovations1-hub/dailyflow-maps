#!/usr/bin/env python3
"""Cut one PMTiles file per region (countries, and states/provinces where Geofabrik splits them)
from the latest Protomaps world build, and upload each to the maps-latest release."""
import argparse, datetime, hashlib, json, math, os, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__)); import ghup

GEOFABRIK = "https://download.geofabrik.de/index-v1.json"
LIMIT = 1_900_000_000  # GitHub release asset limit is 2 GiB

UA = {"User-Agent": "dailyflow-maps (github.com/renewinnovations1-hub/dailyflow-maps)"}

def get(url, timeout=120, **hdr):
    # Protomaps' CDN answers 403 to Python's default User-Agent, so always send our own.
    return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **hdr}), timeout=timeout)

def latest_build():
    # Newest complete build from Protomaps' own list, then a ranged probe as a fallback.
    try:
        keys = sorted(b["key"] for b in json.load(get("https://build-metadata.protomaps.dev/builds.json")))
        if keys:
            return "https://build.protomaps.com/" + keys[-1]
    except Exception as e:
        print("builds.json failed:", e)
    d = datetime.date.today()
    for i in range(14):
        day = (d - datetime.timedelta(days=i)).strftime("%Y%m%d")
        url = f"https://build.protomaps.com/{day}.pmtiles"
        try:
            get(url, 30, Range="bytes=0-15")
            return url
        except Exception as e:
            print(url, e)
    raise SystemExit("no Protomaps build found in the last 14 days")

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

def brouter_tiles(geom):
    xs, ys = [], []
    def walk(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]); ys.append(c[1])
        else:
            for x in c: walk(x)
    walk(geom["coordinates"])
    out = []
    for lon in range(int(math.floor(min(xs) / 5) * 5), int(math.ceil(max(xs) / 5) * 5), 5):
        for lat in range(int(math.floor(min(ys) / 5) * 5), int(math.ceil(max(ys) / 5) * 5), 5):
            out.append(f"{'W' if lon < 0 else 'E'}{abs(lon)}_{'S' if lat < 0 else 'N'}{abs(lat)}")
    return out

def main():
    a = argparse.ArgumentParser()
    a.add_argument("--shard", type=int, required=True)
    a.add_argument("--shards", type=int, required=True)
    a.add_argument("--maxzoom", type=int, default=14)
    args = a.parse_args()
    os.makedirs("out", exist_ok=True)
    index = json.load(get(GEOFABRIK))["features"]
    parents = {f["properties"].get("parent") for f in index}
    leaves = sorted([f for f in index if f["properties"]["id"] not in parents], key=lambda f: f["properties"]["id"])
    mine = [f for i, f in enumerate(leaves) if i % args.shards == args.shard]
    src = latest_build()
    rows = []
    for f in mine:
        p = f["properties"]; rid = p["id"].replace("/", "-")
        with open("region.geojson", "w") as g:
            json.dump({"type": "Feature", "properties": {}, "geometry": f["geometry"]}, g)
        out = f"{rid}.pmtiles"
        for z in range(args.maxzoom, 9, -1):
            subprocess.run(["pmtiles", "extract", src, out, "--region=region.geojson", f"--maxzoom={z}"], check=True)
            if os.path.getsize(out) < LIMIT:
                break
        ghup.upload("maps-latest", out)
        rows.append({"id": rid, "name": p.get("name", rid), "parent": p.get("parent"),
                     "maxzoom": z, "bytes": os.path.getsize(out), "sha256": sha256(out),
                     "file": out, "brouter": brouter_tiles(f["geometry"]),
                     "built": datetime.date.today().isoformat(), "source": src})
        os.remove(out)
        print("done", rid, rows[-1]["bytes"])
    json.dump(rows, open(f"out/regions-{args.shard}.json", "w"), indent=1)

if __name__ == "__main__":
    main()
