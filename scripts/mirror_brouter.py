#!/usr/bin/env python3
"""Mirror BRouter rd5 routing segments (5x5 degree tiles, whole world) into the sharded releases brouter-s0..s{N-1}.

Each tile goes to the release brouter_shards.shard_of(tile) picks (deterministic by name), so no release passes
~300 assets. Re-runs are cheap: a tile already in its release, unchanged upstream since it was uploaded, is neither
downloaded nor uploaded again. Writes out/brouter-<shard>.json (the tiles of this shard, with release + sha256) and
out/upstream-<shard>.json (the full brouter.de listing, so the catalogue knows which tiles exist at all)."""
import argparse, email.utils, json, os, subprocess, sys, urllib.request, datetime
sys.path.insert(0, os.path.dirname(__file__))
import ghup, brouter_shards as bs


def head(url):
    r = urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers=bs.UA), timeout=60)
    lm = r.headers.get("Last-Modified")
    return int(r.headers.get("Content-Length") or -1), (email.utils.parsedate_to_datetime(lm) if lm else None)


def unchanged(asset, url):
    """True when the release copy has a digest and brouter.de's file has the same size and is older than our upload."""
    if not asset or asset.get("state") != "uploaded" or not asset.get("sha256") or not asset.get("updated_at"):
        return False
    try:
        size, modified = head(url)
    except Exception as e:
        print("HEAD failed, downloading:", url, e); return False
    uploaded = datetime.datetime.fromisoformat(asset["updated_at"].replace("Z", "+00:00"))
    return size == asset["size"] and modified is not None and modified <= uploaded


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--shard", type=int, required=True)
    a.add_argument("--shards", type=int, default=bs.SHARDS)
    args = a.parse_args()
    if not 0 <= args.shard < args.shards:
        raise SystemExit("bad --shard")
    os.makedirs("out", exist_ok=True)
    names = bs.upstream_tiles()
    json.dump(names, open(f"out/upstream-{args.shard}.json", "w"))
    mine = [n for n in names if bs.shard_of(n, args.shards) == args.shard]
    tag = f"{bs.TAG_PREFIX}{args.shard}"
    print(f"{len(names)} tiles upstream, {len(mine)} in {tag}", flush=True)
    if len(mine) > bs.MAX_ASSETS:
        raise SystemExit(f"{tag} would hold {len(mine)} tiles (> {bs.MAX_ASSETS}); raise BROUTER_SHARDS")
    ghup.cap = bs.MAX_ASSETS
    ghup.check_room(tag, [n + ".rd5" for n in mine])          # fail fast, before any download
    rows, stats = [], {"skipped": 0, "uploaded": 0, "reused": 0}
    for n in mine:
        f = n + ".rd5"; url = bs.UPSTREAM + f
        asset = ghup.existing(tag).get(f)
        if unchanged(asset, url):
            rows.append({"tile": n, "file": f, "bytes": asset["size"], "sha256": asset["sha256"], "release": tag})
            stats["reused"] += 1; continue
        subprocess.run(["curl", "-sfL", "--retry", "5", "-A", bs.UA["User-Agent"], "-o", f, url], check=True)
        h = ghup.sha256(f)
        stats[ghup.upload(tag, f, h)] += 1
        rows.append({"tile": n, "file": f, "bytes": os.path.getsize(f), "sha256": h, "release": tag})
        os.remove(f)
    json.dump(rows, open(f"out/brouter-{args.shard}.json", "w"), indent=1)
    print(tag, stats, flush=True)


if __name__ == "__main__":
    main()
