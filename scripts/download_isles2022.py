"""Reproducible downloader and BIDS verifier for the official ISLES 2022 dataset.

Source: https://zenodo.org/records/7960856 (DOI: 10.5281/zenodo.7960856)
Usage:
    python scripts/download_isles2022.py
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request
import zipfile

ZENODO_RECORD_API = "https://zenodo.org/api/records/7960856"
DEFAULT_DEST = Path(__file__).resolve().parents[1] / "data" / "ISLES-2022"


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(url: str, dest: Path) -> None:
    print(f"Downloading {url} -> {dest} ...")
    with urllib.request.urlopen(url) as resp, dest.open("wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        downloaded = 0
        while True:
            buf = resp.read(1024 * 256)
            if not buf:
                break
            out.write(buf)
            downloaded += len(buf)
            if total > 0:
                pct = downloaded * 100.0 / total
                print(f"\r  {downloaded / (1024*1024):.1f} / {total / (1024*1024):.1f} MB ({pct:.1f}%)", end="")
    print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Download and extract ISLES 2022 from Zenodo 7960856.")
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="Destination directory (default: data/ISLES-2022)")
    args = parser.parse_args()

    args.dest.mkdir(parents=True, exist_ok=True)
    print(f"Querying Zenodo API: {ZENODO_RECORD_API}")
    try:
        with urllib.request.urlopen(ZENODO_RECORD_API, timeout=20) as resp:
            record = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"Failed to query Zenodo API: {exc}")
        print("Manual download fallback: visit https://zenodo.org/records/7960856 and extract into", args.dest)
        return 1

    files = record.get("files", [])
    if not files:
        print("No files reported by Zenodo record API.")
        return 1

    for f in files:
        key = f["key"]
        dl_url = f["links"]["self"]
        expected_checksum = f.get("checksum", "").replace("md5:", "")
        out_path = args.dest / key

        if not out_path.exists():
            download_file(dl_url, out_path)
        else:
            print(f"Archive already exists: {out_path}")

        if expected_checksum:
            actual = md5_file(out_path)
            if actual != expected_checksum:
                print(f"ERROR: MD5 mismatch for {key}: expected {expected_checksum}, got {actual}")
                return 1
            print(f"Verified MD5 checksum for {key}.")

        if key.lower().endswith(".zip"):
            print(f"Extracting {key} into {args.dest} ...")
            with zipfile.ZipFile(out_path, "r") as zf:
                zf.extractall(args.dest)

    sub_count = len(list(args.dest.rglob("sub-*")))
    print(f"ISLES 2022 setup complete. Discovered {sub_count} BIDS subject entries in {args.dest}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
