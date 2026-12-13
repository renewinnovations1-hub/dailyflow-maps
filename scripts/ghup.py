"""Rate-limit-safe, idempotent uploads to a GitHub release.

- Lists a release once (REST, paginated, so releases with hundreds of assets are read completely), with each asset's
  size, sha256 digest (GitHub publishes one per asset) and update time.
- Skips a file already there with the same sha256 (or, when GitHub has no digest for it, the same size).
- Fails FAST when the release is at its asset cap (GitHub: 1,000; ours: ghup.cap) or GitHub answers 422 - retrying
  those can never succeed and used to burn ~1h45m per job.
- Backs off (1, 2, 4 ... up to 15 minutes, 6 tries) only on errors that can pass: rate limits, 5xx, network.
GITHUB_TOKEN allows about 1,000 API calls an hour per repo, so a short pause follows every upload."""
import hashlib, os, subprocess, time

GITHUB_HARD_CAP = 1000
cap = GITHUB_HARD_CAP          # callers may lower it (mirror_brouter sets brouter_shards.MAX_ASSETS)
_cache = {}
_FATAL = ("422", "validation failed", "too many", "already_exists", "asset limit", "maximum number")


class CapReached(SystemExit):
    pass


def repo():
    r = os.environ.get("GITHUB_REPOSITORY")
    if not r:
        raise SystemExit("GITHUB_REPOSITORY is not set")
    return r


def _gh(args):
    return subprocess.run(["gh"] + args, capture_output=True, text=True)


def _retrying(args, what):
    for i in range(6):
        r = _gh(args)
        if r.returncode == 0:
            return r.stdout
        err = r.stderr.strip()[:300]
        if any(k in err.lower() for k in _FATAL) or "404" in err:
            raise SystemExit(f"{what} failed (not retrying): {err}")
        wait = min(60 * 2 ** i, 900); print(f"{what} failed, waiting {wait}s: {err}", flush=True); time.sleep(wait)
    raise SystemExit(f"{what} kept failing")


def existing(tag, refresh=False):
    """{name: {"size", "sha256", "updated_at", "state"}} for every asset of the release (any state: all count to the cap)."""
    if refresh or tag not in _cache:
        rid = _retrying(["api", f"repos/{repo()}/releases/tags/{tag}", "--jq", ".id"], f"find release {tag}").strip()
        out = _retrying(["api", "--paginate", f"repos/{repo()}/releases/{rid}/assets?per_page=100",
                         "--jq", '.[] | [.name, .size, (.digest // ""), .updated_at, .state] | @tsv'], f"list release {tag}")
        assets = {}
        for line in out.splitlines():
            if not line.strip():
                continue
            name, size, digest, upd, state = (line.split("\t") + [""] * 5)[:5]
            # A "starter" asset is an upload that never finished: it holds a slot but is not a usable file.
            assets[name] = {"size": int(size or 0), "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else "",
                            "updated_at": upd, "state": state or "uploaded"}
        _cache[tag] = assets
        print(f"{tag}: {len(assets)} assets already", flush=True)
    return _cache[tag]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def already(tag, name, size, digest=None):
    a = existing(tag).get(name)
    if not a or a.get("state") != "uploaded" or a["size"] != size:
        return False
    return a["sha256"] == digest if (digest and a["sha256"]) else True


def check_room(tag, new_names):
    """Fail before uploading anything when the files that are not yet in the release would pass the cap."""
    have = existing(tag)
    adding = [n for n in set(new_names) if n not in have]
    if len(have) + len(adding) > cap:
        raise CapReached(f"{tag} has {len(have)} assets; adding {len(adding)} more passes the cap of {cap}. "
                         "Raise the shard count instead of retrying.")


def upload(tag, path, digest=None):
    name = os.path.basename(path); size = os.path.getsize(path)
    digest = digest or sha256(path)
    if already(tag, name, size, digest):
        print("skip (already uploaded)", name, flush=True); return "skipped"
    have = existing(tag)
    if name not in have and len(have) >= cap:
        raise CapReached(f"{tag} already has {len(have)} assets (cap {cap}); not uploading {name}")
    args = ["release", "upload", tag, path] + (["--clobber"] if name in have else [])
    _retrying(args, f"upload {name} to {tag}")
    have[name] = {"size": size, "sha256": digest, "updated_at": "", "state": "uploaded"}
    time.sleep(3)
    return "uploaded"
