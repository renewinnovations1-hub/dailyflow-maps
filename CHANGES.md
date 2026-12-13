# Download sizes: count every place once, and show the real totals (2026-12-13)

Builds on the routing-shard fix (its notes are further down). Apply both together, or this one on top of it.

## Where "75 GB" comes from (live data, 2026-12-13)
It is the **whole world**, not the USA. The app never shows a world total; adding up the published list does:

| | World | United States |
|---|---|---|
| Map files, adding up every row of regions.json | 85.8 GB (= 79.9 GiB, 522 assets on `maps-latest`) | 13.9 GB (59 rows) |
| Map files, combined extracts left out | **73.3 GB** | **8.8 GB** (incl. Puerto Rico, Virgin Islands, US Pacific) |
| Map tiles, exact: every tile counted once across all files | 68.1 GB | 8.0 GB (50 states + DC) |
| Directions in the catalogue today (only 286 tiles; see the shard fix) | 2.5 GB | – |
| Directions, all brouter.de tiles, each once | 10.1 GB (1,142 tiles) | 1.8 GB (110 tiles, 50 states + DC) |

73.3 GB maps + 2.5 GB directions = 75.8 GB is the closest match to the "75 GB" figure.

Why the list over-counts: Geofabrik publishes 10 **combined extracts** that repeat other regions in full, and the build
cuts each one as its own file: us-midwest (1.9 GB), dach (1.7), alps (1.4), britain-and-ireland (1.5),
us-south (1.3), great-britain (1.3), sea (1.1), us-west (1.0), us-northeast (0.9), south-africa-and-lesotho (0.4)
= **12.5 GB** of the 85.8 GB. Checked against Geofabrik's polygons: each is 85-100% covered by other regions (the rest is
sea buffer).

USA like for like vs Organic Maps' 13.7 GB (maps + routing + search, 154 files): **ours is 8.0 GB maps + 1.8 GB
directions = 9.9 GB**, already ~28% smaller.

## What changed (scripts/workflow only - no app change, nothing on the map looks different)
| File | Change |
|---|---|
| `scripts/sizes.py` (new) | The list of combined extracts and the totals: maps once per place, directions once per 5x5 tile, for the world and the USA, plus the "add up every row" figure for comparison. |
| `scripts/make_catalogue.py` | Writes `totals` into regions.json and marks combined extracts with `"covers_other_regions": true` (both ignored by the app's parser; every field the app reads is unchanged - checked by the test). Prints the size table and puts it in the run's **Summary** page on GitHub. New `--skip-composites`. |
| `scripts/size_report.py` (new) | `python3 scripts/size_report.py [regions.json or URL] [--brouter-de]` prints the same table for any catalogue. |
| `scripts/build_maps.py`, `.github/workflows/regions.yml` | New manual input **skip_composites**, **off by default**. Off = same 521 regions as today. On = the 10 combined extracts are not built or listed (saves 12.5 GB (15%) of map files on the release and that share of build time). |
| `tests/test_offline.py` | Checks the totals, that only the new key is added to regions, and that skip_composites drops only the combined extracts. |
| `README.md` | "How big is it" section. |

## Owner decides
- **skip_composites** (default off). Turning it on removes 10 rows from the region list (US Midwest, US South,
  US Northeast, US West, DACH, Alps, Britain and Ireland, Great Britain, SEA, South Africa and Lesotho). Every place in
  them is still downloadable through its states/countries. Anyone who already downloaded one of those keeps it, but
  "Check for a newer map" will say the region list doesn't have it. That's why it's off until you say so.
- The bigger savings below change the map's look or need an app update, so none of them are in this zip.

## How to apply
Unzip over the repo root (replace `.github/workflows/regions.yml`, `scripts/*`, `tests/`, `README.md`, `CHANGES.md`;
adds `scripts/sizes.py`, `scripts/size_report.py`). Commit. The next run (any mode) shows the size table on its Summary
page and in regions.json `totals`. Offline checks: `python3 tests/test_offline.py`.

---

# (Earlier) Routing tiles: shard across releases, never drop a tile silently (2026-12-13)

## What was wrong (checked against the live repo, 2026-12-13)
- brouter.de publishes **1,142** rd5 tiles. GitHub allows **1,000** assets per release.
- `brouter-latest` holds **1,000** assets: 999 uploaded + 1 half-finished upload (`W55_N0.rd5`, state `starter`) that still
  takes a slot. 143 tiles never made it. Each failed upload was retried with 1-15 min back-off, so 3 of the 4 brouter
  jobs died after ~1h45m.
- A failed job never wrote its `out/brouter-N.json`, so the catalogue only knew the **286** tiles of the one job that
  finished, even though 713 more were sitting on the release. `make_catalogue.py` then quietly removed every other
  tile from the regions: **172 of 521** regions have `"brouter": []`/`brouter_bytes: 0`, and **493 of 521** are missing
  at least one tile they need.
- Side bug: a region's tiles came from one bbox around the whole region, so regions Geofabrik splits at the
  antimeridian (Alaska, Fiji, New Zealand, Far East Russia, Kiribati, Tuvalu, US Pacific, Antarctica) asked for every
  tile from -180 to 180.

## What changed
| File | Change |
|---|---|
| `scripts/brouter_shards.py` (new) | Shared rules: shard = sha256(tile name) mod `BROUTER_SHARDS` (4) → release `brouter-s0..s3`, at most 950 per release (now ~275-301 each). Tile naming E5_N45 = lon 5..10, lat 45..50. One bbox per polygon, so the antimeridian regions get only their own tiles. |
| `scripts/mirror_brouter.py` | Uploads each tile to its own shard release. Checks room **before** downloading anything and stops at once if the cap would be passed. Re-runs skip tiles already there and unchanged on brouter.de. Writes `out/brouter-N.json` (now with `release`) and `out/upstream-N.json` (brouter.de's full list). |
| `scripts/ghup.py` | Reads every asset (paginated REST, including GitHub's sha256 `digest` and `state`). Skips an asset only if it is fully `uploaded` with the same sha256 (same size if no digest); a `starter` leftover is replaced. **Fails fast** on the asset cap / HTTP 422 / validation errors; back-off only for errors that can pass (6 tries). |
| `scripts/build_maps.py` | Region rows also carry `bboxes` (one per polygon); `brouter` comes from them. Upload passes the sha256 so it is not hashed twice. |
| `scripts/make_catalogue.py` | Works out each region's required tiles from its bboxes ∩ brouter.de's list. Gives every tile its own shard URL + bytes + sha256. With `--verify-releases` it checks each tile against the live shard release. **Exits 1 and writes nothing** if a brouter job produced no output, a tile is in the wrong shard, a tile is not in its release, or any region would lose a tile. `--reuse-live-regions` handles routing-only runs. |
| `.github/workflows/regions.yml` | `BROUTER_SHARDS: 4`. `prepare` creates `brouter-s0..s3`. Brouter artifacts include `upstream-*.json`. The catalogue checks first and publishes `regions.json` only if the check passes. New manual input **routing_only** skips the 20 map jobs. Added a `concurrency` group so two runs never upload at once. |
| `tests/test_offline.py` (new) | Offline checks: tile naming, edges, antimeridian, shard balance (even all 2,592 possible tiles stay ≤950 per shard), and that a missing tile fails the build. |
| `README.md` | Updated for the shard releases and routing_only. |

The `regions.json` schema is still version 1 and keeps every field the app reads. These fields are new and the app ignores them: `brouter{}.release`, `regions[].bboxes`, and top-level `brouter_releases`.

## How to apply
1. Unzip this over the repo root, replacing the files that are there (`.github/workflows/regions.yml`, `scripts/*`, `README.md`) and adding `scripts/brouter_shards.py`, `tests/`, and this file. Commit to the default branch.
2. Go to **Actions → Build world regions → Run workflow** and tick **routing_only** (the maps on `maps-latest` are fine, so they don't need rebuilding).
   That run creates `brouter-s0..s3`, mirrors all ~1,142 tiles (about 2-3 h, two jobs at a time), and checks them. It replaces `regions.json` only if every region has every tile it needs. If a job fails, run the workflow again: anything already uploaded is skipped.
3. Check the catalogue job's last log line. It should read about `521 regions, 1142 routing tiles {'brouter-s0': 289, 'brouter-s1': 275, 'brouter-s2': 277, 'brouter-s3': 301}`.
4. The monthly scheduled run (3rd of the month) does maps + routing together with the same checks. No change is needed.

**brouter-latest: keep it, don't delete it.** The app still has it as a hard-coded fallback for tiles it can't find in the catalogue (`FinderMapsCatalog.BROUTER_RELEASE_BASE`). Leaving its 999 tiles frozen does no harm, and a missing one falls through to brouter.de. If you ever do delete it, the app gets a 404 and goes straight to brouter.de, so routing still works. Nothing new writes to it any more.

## App
No app update is needed. `MapDownloadService.regionJob` downloads each tile from the `url` in the catalogue, so the shard URLs work as they are. `segmentsJob` tries the catalogue URL, then `brouter-latest`, then brouter.de.
