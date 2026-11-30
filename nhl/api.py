"""Tiny client for the public (unofficial) NHL web API: https://api-web.nhle.com

Environment variables:
  NHL_FIXTURES=dir   read responses from JSON files in `dir` instead of the network
  NHL_RECORD=dir     save every network response into `dir` (to create fixtures)
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://api-web.nhle.com"
FIXTURES = os.environ.get("NHL_FIXTURES")
RECORD = os.environ.get("NHL_RECORD")


def fixture_name(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", path.strip("/")) + ".json"


def get(path: str, retries: int = 3):
    return get_url(BASE + path, retries, fixture_key=path)


def get_url(url: str, retries: int = 3, fixture_key: str = None):
    path = fixture_key or re.sub(r"^https?://", "", url)
    if FIXTURES:
        fp = os.path.join(FIXTURES, fixture_name(path))
        if not os.path.exists(fp):
            raise FileNotFoundError(f"No fixture for {path} ({fp})")
        with open(fp, encoding="utf-8") as f:
            return json.load(f)

    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "personal-hockey-schedule/1.0 (non-commercial hobby project)"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.load(resp)
            if RECORD:
                os.makedirs(RECORD, exist_ok=True)
                with open(os.path.join(RECORD, fixture_name(path)), "w", encoding="utf-8") as f:
                    json.dump(data, f)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404 or attempt == retries - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries - 1:
                raise
        time.sleep(1.5 * (attempt + 1))


def get_many(paths, workers: int = 4):
    """Fetch many paths in parallel. Failed requests map to None (logged), never crash the build."""
    def one(p):
        try:
            return p, get(p)
        except Exception as e:  # noqa: BLE001
            print(f"  ! failed {p}: {e}")
            return p, None

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return dict(ex.map(one, paths))
