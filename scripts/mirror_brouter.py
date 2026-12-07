#!/usr/bin/env python3
"""Mirror BRouter rd5 routing segments (5x5 degree tiles, whole world) into the brouter-latest release."""
import argparse, hashlib, json, os, re, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__)); import ghup
BASE = "https://brouter.de/brouter/segments4/"

def main():
    a = argparse.ArgumentParser()
    a.add_argument("--shard", type=int, required=True)
    a.add_argument("--shards", type=int, required=True)
    args = a.parse_args()
    os.makedirs("out", exist_ok=True)
    html = urllib.request.urlopen(urllib.request.Request(BASE, headers={"User-Agent": "dailyflow-maps (github.com/renewinnovations1-hub/dailyflow-maps)"}), timeout=120).read().decode()
    names = sorted(set(re.findall(r'href="([EW]\d+_[NS]\d+\.rd5)"', html)))
    rows = []
    for i, n in enumerate(names):
        if i % args.shards != args.shard:
            continue
        subprocess.run(["curl", "-sfL", "--retry", "5", "-o", n, BASE + n], check=True)
        h = hashlib.sha256(open(n, "rb").read()).hexdigest()
        ghup.upload("brouter-latest", n)
        rows.append({"tile": n[:-4], "file": n, "bytes": os.path.getsize(n), "sha256": h})
        os.remove(n)
    json.dump(rows, open(f"out/brouter-{args.shard}.json", "w"), indent=1)

if __name__ == "__main__":
    main()
