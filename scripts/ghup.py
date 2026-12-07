"""Rate-limit-safe uploads to a GitHub release.
GITHUB_TOKEN allows about 1,000 API calls an hour per repo, and every upload costs several,
so: list the release once, skip files already there with the same size, and on any failure
back off (1, 2, 4 ... up to 15 minutes) instead of dying."""
import json, os, subprocess, time

_cache = {}

def existing(tag):
    if tag not in _cache:
        for i in range(8):
            r = subprocess.run(["gh", "release", "view", tag, "--json", "assets"], capture_output=True, text=True)
            if r.returncode == 0:
                _cache[tag] = {a["name"]: a.get("size", 0) for a in json.loads(r.stdout)["assets"]}
                break
            wait = min(60 * 2 ** i, 900); print("list failed, waiting", wait, "s:", r.stderr.strip()[:200]); time.sleep(wait)
        else:
            raise SystemExit("could not list release " + tag)
    return _cache[tag]

def already(tag, name, size):
    return existing(tag).get(name) == size

def upload(tag, path):
    name = os.path.basename(path); size = os.path.getsize(path)
    if already(tag, name, size):
        print("skip (already uploaded)", name); return
    args = ["gh", "release", "upload", tag, path] + (["--clobber"] if name in existing(tag) else [])
    for i in range(10):
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode == 0:
            existing(tag)[name] = size; time.sleep(3); return
        wait = min(60 * 2 ** i, 900); print("upload failed, waiting", wait, "s:", r.stderr.strip()[:200]); time.sleep(wait)
    raise SystemExit("upload kept failing: " + name)
