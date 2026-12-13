# DailyFlow world maps

Hosts the Finder's optional downloads: one map file per country or state, plus the road data for directions, covering the whole world. Rebuilds itself monthly. Free, using GitHub Releases.

## Set up (about 5 minutes)
1. On GitHub, create a new **public** repository, e.g. `dailyflow-maps`. Public is needed so the app can download without a login.
2. Upload everything in this folder (keep the `.github/workflows` and `scripts` folders) and commit.
3. Open the **Actions** tab, enable workflows if asked, pick **Build world regions**, and press **Run workflow**.
4. The first run takes several hours. When it's done, the **Releases** page has `maps-latest` (map files + `regions.json`) and `brouter-s0` … `brouter-s3` (road data, split in four because GitHub allows at most 1,000 files per release).
5. Tell Hark your `owner/repo` name, and the Finder will read
   `https://github.com/OWNER/REPO/releases/download/maps-latest/regions.json`.

## Notes
- Maps: Protomaps world build, cut per Geofabrik region at zoom 14 (drops a zoom level only if a region would pass GitHub's 2 GB file limit).
- Directions: BRouter segments mirrored from brouter.de (5x5 degree tiles), spread over `brouter-s0..s3` by a hash of the tile name (`scripts/brouter_shards.py`). `regions.json` gives every tile its own URL, size and sha256, and the build stops (publishing nothing) if any region would be missing a tile.
- Road data only: **Run workflow** with *routing_only* ticked mirrors the tiles and republishes `regions.json` without rebuilding the map files.
- Offline checks: `python3 tests/test_offline.py`.
- How big is it: each run's **Summary** page (and `totals` in regions.json) shows the world and the USA with every place
  counted once. Adding up every row over-counts, because Geofabrik's combined extracts (US Midwest, DACH, Alps, ...;
  list in `scripts/sizes.py`) repeat other regions in full. 2026-12-13: world 73.3 GB maps + 10.1 GB directions; USA
  8.8 GB + 1.8 GB. `python3 scripts/size_report.py --brouter-de` prints it for the live catalogue. A new combined extract
  at Geofabrik is not detected by itself: add it to `COMPOSITES` in `scripts/sizes.py`.
- Leave the combined extracts out: **Run workflow** with *skip_composites* ticked (off by default; it removes those 10
  rows from the app's list).
- Map data © OpenStreetMap contributors (ODbL). Show this credit in the app.
