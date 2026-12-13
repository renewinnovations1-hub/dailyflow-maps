#!/usr/bin/env python3
"""No-network checks for the shard + catalogue logic: python3 tests/test_offline.py"""
import hashlib, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import brouter_shards as bs, make_catalogue as mc, sizes

assert bs.tile_name(5, 45) == "E5_N45" and bs.tile_name(-95, 30) == "W95_N30" and bs.tile_name(0, -5) == "E0_S5"
# Andorra (lon 1.4..1.8, lat 42.4..42.7) -> E0_N40 only; a zero-width box still gets its tile.
assert bs.tiles_for_bboxes([[1.4, 42.4, 1.8, 42.7]]) == ["E0_N40"]
assert bs.tiles_for_bboxes([[5.0, 45.0, 5.0, 45.0]]) == ["E5_N45"]
# A box ending exactly on a tile edge does not pull in the next tile.
assert bs.tiles_for_bboxes([[5.0, 45.0, 10.0, 50.0]]) == ["E5_N45"]
# Antimeridian: per-polygon boxes, not one -180..180 box.
fiji = {"type": "MultiPolygon", "coordinates": [[[[177, -18], [180, -18], [180, -16], [177, -16], [177, -18]]],
                                                [[[-180, -18], [-179, -18], [-179, -16], [-180, -16], [-180, -18]]]]}
assert bs.tiles_for_bboxes(bs.bboxes_of(fiji)) == ["E175_S20", "W180_S20"], bs.tiles_for_bboxes(bs.bboxes_of(fiji))
# Sharding is deterministic and balanced enough for every lon/lat tile on Earth (worst case: all 2,592 exist).
every = [bs.tile_name(x, y) for x in range(-180, 180, 5) for y in range(-90, 90, 5)]
counts = [sum(1 for t in every if bs.shard_of(t, 4) == i) for i in range(4)]
assert max(counts) <= bs.MAX_ASSETS, counts
assert bs.shard_of("E5_N45") == bs.shard_of("E5_N45.rd5")


def parts(dirn, tiles_mirrored, upstream):
    json.dump([{"id": "andorra", "name": "Andorra", "parent": "europe", "maxzoom": 14, "bytes": 1, "sha256": "x",
                "file": "andorra.pmtiles", "brouter": ["E0_N40"], "bboxes": [[1.4, 42.4, 1.8, 42.7]]}],
              open(os.path.join(dirn, "regions-0.json"), "w"))
    json.dump(upstream, open(os.path.join(dirn, "upstream-0.json"), "w"))
    for i in range(4):
        json.dump([{"tile": t, "file": t + ".rd5", "bytes": 10, "sha256": hashlib.sha256(t.encode()).hexdigest(),
                    "release": bs.tag_for(t, 4)} for t in tiles_mirrored if bs.shard_of(t, 4) == i],
                  open(os.path.join(dirn, f"brouter-{i}.json"), "w"))


with tempfile.TemporaryDirectory() as d:
    parts(d, ["E0_N40", "E5_N45"], ["E0_N40", "E5_N45"])
    cat, err, _ = mc.build(d, 4, "o/r")
    assert not err, err
    r = cat["regions"][0]
    assert r["brouter"] == ["E0_N40"] and r["brouter_bytes"] == 10
    assert cat["brouter"]["E0_N40"]["url"] == f"https://github.com/o/r/releases/download/{bs.tag_for('E0_N40', 4)}/E0_N40.rd5"
with tempfile.TemporaryDirectory() as d:
    parts(d, ["E5_N45"], ["E0_N40", "E5_N45"])          # Andorra's tile missing -> must fail, not drop it
    cat, err, _ = mc.build(d, 4, "o/r")
    assert any("andorra" in e for e in err), err
# Sizes: a combined extract (us-midwest) and a shared routing tile are counted once; every app field is untouched.
cat = {"regions": [
    {"id": "us-ohio", "parent": "us", "bytes": 100, "brouter": ["W85_N40"], "brouter_bytes": 7},
    {"id": "us-indiana", "parent": "us", "bytes": 80, "brouter": ["W85_N40", "W90_N35"], "brouter_bytes": 12},
    {"id": "us-midwest", "parent": "us", "bytes": 175, "brouter": ["W85_N40", "W90_N35"], "brouter_bytes": 12},
    {"id": "andorra", "parent": "europe", "bytes": 5, "brouter": ["E0_N40"], "brouter_bytes": 3}],
    "brouter": {"W85_N40": {"bytes": 7}, "W90_N35": {"bytes": 5}, "E0_N40": {"bytes": 3}}}
before = json.dumps(cat["regions"], sort_keys=True)
t = sizes.mark(cat)
assert t["united_states"]["maps_bytes"] == 180 and t["united_states"]["maps_bytes_every_row"] == 355
assert t["united_states"]["routing_bytes"] == 12 and t["united_states"]["routing_tiles"] == 2
assert t["world"]["total_bytes"] == 185 + 15 and t["world"]["composite_regions"] == 1
assert t["world"]["every_button_bytes"] == 355 + 5 + 34
assert [r["id"] for r in cat["regions"] if r.get("covers_other_regions")] == ["us-midwest"]
for r, o in zip(cat["regions"], json.loads(before)):   # only the new, app-ignored key was added
    assert {k: v for k, v in r.items() if k != "covers_other_regions"} == o
with tempfile.TemporaryDirectory() as d:   # --skip-composites drops only the combined extracts from the list
    parts(d, ["E0_N40", "E5_N45"], ["E0_N40", "E5_N45"])
    rows = json.load(open(os.path.join(d, "regions-0.json")))
    rows.append(dict(rows[0], id="dach", name="DACH", file="dach.pmtiles"))
    json.dump(rows, open(os.path.join(d, "regions-0.json"), "w"))
    cat, err, _ = mc.build(d, 4, "o/r")
    assert not err and {r["id"] for r in cat["regions"]} == {"andorra", "dach"} and cat["totals"]["world"]["maps_bytes"] == 1
    cat, err, _ = mc.build(d, 4, "o/r", skip_composites=True)
    assert not err and [r["id"] for r in cat["regions"]] == ["andorra"]
print("ok")
