# DailyFlow world maps

Hosts the Finder's optional downloads: one map file per country or state, plus the road data for directions, covering the whole world. Rebuilds itself monthly. Free, using GitHub Releases.

## Set up (about 5 minutes)
1. On GitHub, create a new **public** repository, e.g. `dailyflow-maps`. Public is needed so the app can download without a login.
2. Upload everything in this folder (keep the `.github/workflows` and `scripts` folders) and commit.
3. Open the **Actions** tab, enable workflows if asked, pick **Build world regions**, and press **Run workflow**.
4. The first run takes several hours. When it's done, the **Releases** page has `maps-latest` (map files + `regions.json`) and `brouter-latest` (road data).
5. Tell Hark your `owner/repo` name, and the Finder will read
   `https://github.com/OWNER/REPO/releases/download/maps-latest/regions.json`.

## Notes
- Maps: Protomaps world build, cut per Geofabrik region at zoom 14 (drops a zoom level only if a region would pass GitHub's 2 GB file limit).
- Directions: BRouter segments mirrored from brouter.de (5x5 degree tiles).
- Map data © OpenStreetMap contributors (ODbL). Show this credit in the app.
