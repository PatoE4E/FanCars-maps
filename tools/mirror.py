"""Mirror the CoMaps regional maps of one catalog version into this repo's GitHub Releases.

The FanCars game pins CoMaps map version 261004. Upstream CDNs drop old versions, so FanCars
keeps its own public copy: phones download maps from here, and the map certifier reads them too.

  python tools/mirror.py plan                 -> print the release tags (creates nothing)
  python tools/mirror.py copy --shard I --shards N
  python tools/mirror.py manifest             -> writes catalog/<v>/manifest.json

Each file is checked against the SHA-1 and size in countries.txt before upload.
Needs the gh CLI with GH_TOKEN (contents: write) and GITHUB_REPOSITORY.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = 261004
ORIGINS = ("https://mapgen-fi-1.comaps.app", "https://cdn-fi-1.comaps.app")
PER_RELEASE = 800  # GitHub allows up to 1000 assets per release
ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog" / str(VERSION) / "countries.txt"


def regions():
    catalog = json.loads(CATALOG.read_bytes())
    if catalog["v"] != VERSION:
        sys.exit("catalog version mismatch")
    found = []

    def walk(node):
        if "s" in node and "sha1_base64" in node:
            found.append(node)
        for child in node.get("g", []):
            walk(child)
    walk(catalog)
    unique = {}
    for node in found:  # a region can be listed under more than one group
        if node["id"] in unique and unique[node["id"]]["sha1_base64"] != node["sha1_base64"]:
            sys.exit(f"region {node['id']} listed twice with different files")
        unique[node["id"]] = node
    found = sorted(unique.values(), key=lambda n: n["id"])
    names = {}
    for index, node in enumerate(found):
        node["asset"] = re.sub(r"[^A-Za-z0-9._-]", "_", node["id"]) + ".mwm"
        node["tag"] = f"maps-{VERSION}-{1 + index // PER_RELEASE}"
        if node["asset"] in names:
            sys.exit(f"asset name clash: {node['id']} / {names[node['asset']]}")
        names[node["asset"]] = node["id"]
    return catalog, found


def gh(*args, capture=True):
    result = subprocess.run(["gh", *args], capture_output=capture, text=True)
    if result.returncode:
        raise RuntimeError(f"gh {' '.join(args[:3])} failed: {result.stderr.strip()[-400:]}")
    return result.stdout


def existing_assets(tag):
    repo = os.environ["GITHUB_REPOSITORY"]
    out = gh("api", "--paginate", f"repos/{repo}/releases/tags/{tag}", "--jq", ".assets[] | [.name, .size] | @tsv")
    assets = {}
    for line in out.splitlines():
        name, size = line.split("\t")
        assets[name] = int(size)
    return assets


def sha1_b64(path):
    digest = hashlib.sha1()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return base64.b64encode(digest.digest()).decode()


def fetch(catalog, node, target):
    quoted = urllib.parse.quote(node["id"] + ".mwm", safe="")
    for origin in ORIGINS:
        url = f"{origin}/maps/{catalog['map_series']}/{VERSION}/{quoted}"
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "FanCars-map-mirror/1"})
            with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as out:
                while chunk := response.read(1 << 20):
                    out.write(chunk)
            if target.stat().st_size == node["s"] and sha1_b64(target) == node["sha1_base64"]:
                return origin
            print(f"{node['id']}: {origin} gave a file that does not match the catalog")
        except Exception as error:  # try the next origin
            print(f"{node['id']}: {origin} failed ({error})")
    raise RuntimeError(f"{node['id']} unavailable from every origin")


def copy(shard, shards):
    catalog, nodes = regions()
    mine = [n for i, n in enumerate(nodes) if i % shards == shard]
    have = {}
    failed = []
    done = 0
    for node in mine:
        if node["tag"] not in have:
            have[node["tag"]] = existing_assets(node["tag"])
        if have[node["tag"]].get(node["asset"]) == node["s"]:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / node["asset"]
            try:
                origin = fetch(catalog, node, target)
                gh("release", "upload", node["tag"], str(target), "--clobber")
                done += 1
                print(f"copied {node['id']} ({node['s'] / 1e6:.0f} MB) from {origin}", flush=True)
            except Exception as error:
                failed.append(node["id"])
                print(f"FAILED {node['id']}: {error}", flush=True)
    print(f"shard {shard}/{shards}: {len(mine)} regions, {done} copied now, {len(failed)} failed")
    if failed:
        sys.exit("failed: " + ", ".join(failed))


def manifest():
    catalog, nodes = regions()
    repo = os.environ["GITHUB_REPOSITORY"]
    have = {}
    out = {"version": VERSION, "map_series": catalog["map_series"],
           "attribution": "Map data (c) OpenStreetMap contributors, ODbL. Map files built by CoMaps.",
           "regions": {}, "missing": []}
    for node in nodes:
        if node["tag"] not in have:
            have[node["tag"]] = existing_assets(node["tag"])
        if have[node["tag"]].get(node["asset"]) != node["s"]:
            out["missing"].append(node["id"])
            continue
        out["regions"][node["id"]] = {
            "url": f"https://github.com/{repo}/releases/download/{node['tag']}/{node['asset']}",
            "size": node["s"], "sha1_base64": node["sha1_base64"]}
    path = CATALOG.parent / "manifest.json"
    path.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"manifest: {len(out['regions'])} regions ready, {len(out['missing'])} missing")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["plan", "copy", "manifest"])
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    args = parser.parse_args()
    if args.command == "plan":
        _, nodes = regions()
        print(" ".join(sorted({n["tag"] for n in nodes})))
    elif args.command == "copy":
        copy(args.shard, args.shards)
    else:
        manifest()


if __name__ == "__main__":
    main()
