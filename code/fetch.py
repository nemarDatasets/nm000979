"""Download the original files of one source dataset into $NEMAR_SIX_DATA/src/<name>/.

Every file is checked against the checksum published by the repository (md5 for
Figshare, sha256 for Mendeley Data). A manifest.json with URL, size and checksum
is written next to the files and is reused later for sourcedata provenance.
"""

import datetime
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DATA = Path(os.environ["NEMAR_SIX_DATA"])
HEADERS = {"User-Agent": "python-requests (EEG BIDS conversion, research use)"}
N_PARALLEL = 4

# One shared session; gateway errors (seen once on Mendeley Data) are retried 5 times.
SESSION = requests.Session()
SESSION.mount(
    "https://",
    HTTPAdapter(max_retries=Retry(total=5, backoff_factor=2, status_forcelist=[502, 503, 504])),
)


def get_json(url):
    resp = SESSION.get(url, headers=HEADERS, timeout=120)
    resp.raise_for_status()
    return resp.json()


def figshare_article_files(article_id):
    article = get_json(f"https://api.figshare.com/v2/articles/{article_id}")
    return [
        dict(
            name=f["name"],
            url=f["download_url"],
            bytes=f["size"],
            algo="md5",
            checksum=f.get("supplied_md5") or f["computed_md5"],
            source=f"https://doi.org/{article['doi']}",
            license=article["license"]["name"],
        )
        for f in article["files"]
    ]


def figshare_collection_files(collection_id):
    articles = get_json(
        f"https://api.figshare.com/v2/collections/{collection_id}/articles?page_size=100"
    )
    coll_doi = f"https://doi.org/10.6084/m9.figshare.c.{collection_id}"
    files = []
    for article in articles:
        for item in figshare_article_files(article["id"]):
            item["collection_source"] = coll_doi
            files.append(item)
    return files


def mendeley_files(dataset_id, version):
    base = f"https://data.mendeley.com/public-api/datasets/{dataset_id}"
    folders = {f["id"]: f["name"] for f in get_json(f"{base}/folders/{version}")}
    files = []
    for folder_id, folder in [("root", ""), *folders.items()]:
        for f in get_json(f"{base}/files?folder_id={folder_id}&version={version}"):
            details = f["content_details"]
            files.append(
                dict(
                    name=str(Path(folder) / f["filename"]),
                    url=details["download_url"],
                    bytes=f["size"],
                    algo="sha256",
                    checksum=details["sha256_hash"],
                    source=f"https://doi.org/10.17632/{dataset_id}.{version}",
                    license="CC BY 4.0",
                )
            )
    return files


SOURCES = {
    "meng2019": lambda: figshare_article_files(7959572),
    "luciw2014": lambda: figshare_collection_files(988376),
    "won2022": lambda: figshare_collection_files(5769449),
    "nasreddine2021": lambda: mendeley_files("5pc2j46cbc", 1),
}


def file_hash(path, algo):
    h = hashlib.new(algo)
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


def download(entry, out_dir):
    dest = out_dir / entry["name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == entry["bytes"]:
        if file_hash(dest, entry["algo"]) == entry["checksum"]:
            return f"ok (cached)  {entry['name']}"
    tmp = dest.with_name(dest.name + ".part")
    try:
        with SESSION.get(entry["url"], headers=HEADERS, stream=True, timeout=300) as resp:
            resp.raise_for_status()
            with open(tmp, "wb") as fh:
                for block in resp.iter_content(1 << 22):
                    fh.write(block)
        got = file_hash(tmp, entry["algo"])
        if got != entry["checksum"]:
            raise RuntimeError(f"checksum mismatch for {entry['name']}: {got}")
        os.replace(tmp, dest)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    return f"ok (fetched) {entry['name']} {entry['bytes'] / 1e6:.0f} MB"


def main(name):
    out_dir = DATA / "src" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    files = SOURCES[name]()
    today = datetime.date.today().isoformat()
    for f in files:
        f["retrieved"] = today
    manifest = DATA / "src" / f"{name}.manifest.json"
    manifest.write_text(json.dumps(files, indent=1))
    print(name, len(files), "files", round(sum(f["bytes"] for f in files) / 1e9, 2), "GB")
    with ThreadPoolExecutor(N_PARALLEL) as pool:
        for msg in pool.map(lambda e: download(e, out_dir), files):
            print(msg, flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
