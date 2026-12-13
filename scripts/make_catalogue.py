#!/usr/bin/env python3
"""Merge shard outputs into regions.json, the catalogue the DailyFlow Finder reads.

usage: make_catalogue.py PARTS_DIR OUT.json [--shards N] [--expect-maps-shards K] [--verify-releases] [--reuse-live-regions]

Schema stays version 1 (the app's FinderMapsCatalog.parse): regions[].brouter is a list of tile names,
regions[].brouter_bytes their total, and brouter{tile: {tile, file, bytes, sha256, url}}. New, ignored by the app:
brouter{}.release, regions[].bboxes, top-level brouter_releases.

Every region's required tiles are recomputed from its bboxes (5x5 degree BRouter naming, E5_N45 = lon 5..10,
lat 45..50) and intersected with brouter.de's own listing (open ocean has no tile). If ANY required tile is not in a
shard release, or a tile sits in the wrong shard, nothing is written and the exit code is 1: a region is never
published with its road data silently dropped."""
import argparse, datetime, glob, json, os, re, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import brouter_shards as bs
import sizes


def load(parts, pattern):
    return sorted(glob.glob(os.path.join(parts, "**", pattern), recursive=True))


def live_regions(repo):
    """Routing-only runs: the regions of the catalogue already published, with bboxes recomputed from Geofabrik."""
    get = lambda u: json.load(urllib.request.urlopen(urllib.request.Request(u, headers=bs.UA), timeout=300))
    cur = get(f"https://github.com/{repo}/releases/download/maps-latest/regions.json")
    geo = {f["properties"]["id"].replace("/", "-"): f["geometry"] for f in get("https://download.geofabrik.de/index-v1.json")["features"]}
    out = []
    for r in cur["regions"]:
        r = {k: v for k, v in r.items() if k not in ("url", "brouter_bytes")}
        if r["id"] in geo:
            r["bboxes"] = bs.bboxes_of(geo[r["id"]])
            r["brouter"] = bs.tiles_for_bboxes(r["bboxes"])
        out.append(r)
    return out


def build(parts, shards, repo, expect_maps=None, release_assets=None, reuse_regions=None, skip_composites=False):
    """Returns (catalogue, errors, warnings). release_assets: {tag: {name: {"size", "sha256"}}} to check against.
    reuse_regions: region rows to use when the parts hold none (routing-only run)."""
    base = f"https://github.com/{repo}/releases/download"
    errors, warnings = [], []
    regions, tiles = [], {}
    maps_files = load(parts, "regions-*.json")
    for p in maps_files:
        regions += json.load(open(p))
    if not regions and reuse_regions is not None:
        regions = reuse_regions; expect_maps = None
        no_box = [r["id"] for r in regions if not r.get("bboxes")]
        if no_box:
            warnings.append(f"{len(no_box)} published regions are no longer in Geofabrik's index; kept their old tile lists: {', '.join(no_box[:20])}")
    if not regions:
        errors.append("no regions-*.json parts found")
    if expect_maps and len(maps_files) < expect_maps:
        warnings.append(f"only {len(maps_files)} of {expect_maps} map shards reported; their regions are not in this catalogue")

    upstream = set()
    for p in load(parts, "upstream-*.json"):
        upstream |= set(json.load(open(p)))
    if not upstream:
        errors.append("no upstream-*.json (brouter.de listing) in the parts: cannot tell which tiles are required")

    brouter_files = load(parts, "brouter-*.json")
    seen_shards = set()
    for p in brouter_files:
        m = re.search(r"brouter-(\d+)\.json$", p)
        if m:
            seen_shards.add(f"{bs.TAG_PREFIX}{m.group(1)}")
        for t in json.load(open(p)):
            want = f"{bs.TAG_PREFIX}{bs.shard_of(t['tile'], shards)}"
            rel = t.get("release") or want
            if rel != want:
                errors.append(f"{t['tile']} was uploaded to {rel} but belongs in {want}")
                continue
            if release_assets is not None:
                a = release_assets.get(rel, {}).get(t["file"])
                if not a:
                    errors.append(f"{t['file']} is listed by the mirror but not present in release {rel}")
                    continue
                if a["size"] != t["bytes"] or (a.get("sha256") and a["sha256"] != t["sha256"]):
                    errors.append(f"{rel}/{t['file']}: release has {a['size']} bytes / {a.get('sha256','')[:12]}, mirror says {t['bytes']} / {t['sha256'][:12]}")
                    continue
            tiles[t["tile"]] = {"tile": t["tile"], "file": t["file"], "bytes": t["bytes"], "sha256": t["sha256"],
                                "url": f"{base}/{rel}/{t['file']}", "release": rel}
    missing_shards = sorted({f"{bs.TAG_PREFIX}{i}" for i in range(shards)} - seen_shards)
    if missing_shards:
        errors.append(f"no mirror output from {', '.join(missing_shards)} (that brouter job failed or produced nothing)")

    not_mirrored = sorted(upstream - set(tiles))
    if not_mirrored:
        errors.append(f"{len(not_mirrored)} brouter.de tiles are not mirrored: {', '.join(not_mirrored[:40])}{' ...' if len(not_mirrored) > 40 else ''}")

    short = {}
    for r in regions:
        r["url"] = f"{base}/maps-latest/{r['file']}"
        need = bs.tiles_for_bboxes(r["bboxes"]) if r.get("bboxes") else list(r.get("brouter", []))
        need = [t for t in need if t in upstream] if upstream else need
        lost = [t for t in need if t not in tiles]
        if lost:
            short[r["id"]] = lost
        r["brouter"] = need
        r["brouter_bytes"] = sum(tiles[t]["bytes"] for t in need if t in tiles)
    if short:
        sample = "; ".join(f"{k}: {', '.join(v[:5])}" for k, v in list(short.items())[:15])
        errors.append(f"{len(short)} regions miss required routing tiles ({sample}{' ...' if len(short) > 15 else ''})")

    cat = {"version": 1, "built": datetime.date.today().isoformat(),
           "regions": sorted(regions, key=lambda r: r["id"]),
           "brouter": dict(sorted(tiles.items())),
           "brouter_releases": [f"{bs.TAG_PREFIX}{i}" for i in range(shards)]}
    if skip_composites:
        cat["regions"] = [r for r in cat["regions"] if r["id"] not in sizes.COMPOSITES]
    sizes.mark(cat)
    return cat, errors, warnings


def list_release(repo, tag):
    rid = subprocess.run(["gh", "api", f"repos/{repo}/releases/tags/{tag}", "--jq", ".id"], capture_output=True, text=True, check=True).stdout.strip()
    out = subprocess.run(["gh", "api", "--paginate", f"repos/{repo}/releases/{rid}/assets?per_page=100", "--jq",
                          '.[] | select(.state == "uploaded") | [.name, .size, (.digest // "")] | @tsv'], capture_output=True, text=True, check=True).stdout
    assets = {}
    for line in out.splitlines():
        if line.strip():
            n, s, d = (line.split("\t") + ["", "", ""])[:3]
            assets[n] = {"size": int(s), "sha256": d.split(":", 1)[1] if d.startswith("sha256:") else ""}
    return assets


def main():
    a = argparse.ArgumentParser()
    a.add_argument("parts"); a.add_argument("out")
    a.add_argument("--shards", type=int, default=bs.SHARDS)
    a.add_argument("--expect-maps-shards", type=int)
    a.add_argument("--reuse-live-regions", action="store_true",
                   help="routing-only run: when no map shard ran, take the regions from the published regions.json")
    a.add_argument("--verify-releases", action="store_true", help="check every tile against the live shard releases (needs gh)")
    a.add_argument("--skip-composites", action="store_true",
                   help="leave the combined extracts (us-midwest, dach, alps, ...; scripts/sizes.py) out of the list")
    args = a.parse_args()
    repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/REPO")
    assets = {f"{bs.TAG_PREFIX}{i}": list_release(repo, f"{bs.TAG_PREFIX}{i}") for i in range(args.shards)} if args.verify_releases else None
    reuse = live_regions(repo) if args.reuse_live_regions and not load(args.parts, "regions-*.json") else None
    cat, errors, warnings = build(args.parts, args.shards, repo, args.expect_maps_shards, assets, reuse, args.skip_composites)
    for w in warnings:
        print("::warning::" + w)
    if errors:
        for e in errors:
            print("::error::" + e)
        raise SystemExit(f"catalogue NOT written: {len(errors)} problem(s) above")
    json.dump(cat, open(args.out, "w"), indent=1)
    per = {}
    for t in cat["brouter"].values():
        per[t["release"]] = per.get(t["release"], 0) + 1
    print(len(cat["regions"]), "regions,", len(cat["brouter"]), "routing tiles", per)
    lines = sizes.summary_lines(cat["totals"])
    print("\n".join(lines))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("## Download sizes\n\n" + "\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
