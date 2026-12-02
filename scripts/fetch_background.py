"""Find one copyright-free photo for today's theme and download it.

The photo must show one of the allowed cover scenes in scripts/scenes.py (now: café
interior, cozy home, cool dark landscape): only that scene's queries are searched, a
result whose description doesn't name the scene (or names a document, portrait, food
close-up...) is skipped, and landscapes must also look dark and cool once downloaded.

Sources, in order: Unsplash, Pexels and Pixabay (free API keys in the
UNSPLASH_ACCESS_KEY, PEXELS_API_KEY and PIXABAY_API_KEY secrets; each is skipped without
its key), then Wikimedia Commons and Openverse (no key, CC0 / public domain only).
Unsplash, Pexels and Pixabay photos are free to use without on-screen credit under their
own licenses; the source is still written into the YouTube
description. Pixabay only counts when it hands out at least the 1920 px frame width
(fullHDURL / imageURL need Pixabay's full API access; the standard key gives 1280 px).
Returns None when nothing suitable is found or every source is unreachable.
"""
import json
import os
import random
import re
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

import scenes

UNSPLASH_API = "https://api.unsplash.com/search/photos"
PEXELS_API = "https://api.pexels.com/v1/search"
PIXABAY_API = "https://pixabay.com/api/"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
OPENVERSE_API = "https://api.openverse.org/v1/images/"
USER_AGENT = "yt-music-daily/1.0 (https://github.com/alexchie/yt-music)"
# Only sharp, large originals: at least 2400 px wide, downloaded at 2560 px so the 1920 px
# frame is a downscale (crisper than a 1:1 copy), and never smaller than the frame itself.
MIN_WIDTH = 2400
MIN_DOWNLOADED_WIDTH = 1920
MIN_RATIO = 1.4  # wide enough to crop to 16:9 without losing most of the picture
DOWNLOAD_WIDTH = 2560
# These Openverse sources only hand out small previews (960-1024 px), never the original.
SMALL_PREVIEW_SOURCES = {"rawpixel", "stocksnap"}


def _get(url, timeout=30, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _plain(html):
    """Commons metadata is HTML; keep the text."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def search_commons(query):
    params = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": 6,  # File: pages
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrlimit": 40,
        "prop": "imageinfo",
        "iiprop": "url|size|extmetadata",
        "iiextmetadatafilter": "License|LicenseShortName|Artist|ObjectName",
        "iiurlwidth": DOWNLOAD_WIDTH,
    })
    pages = json.loads(_get(f"{COMMONS_API}?{params}", timeout=20)).get("query", {}).get("pages", {})
    out = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = {k: (v or {}).get("value", "") for k, v in (info.get("extmetadata") or {}).items()}
        short = _plain(meta.get("LicenseShortName")).lower()
        if meta.get("License", "").lower() == "cc0" or "cc0" in short:
            lic = "CC0 1.0"
        elif meta.get("License", "").lower() == "pd" or short.startswith("public domain"):
            lic = "Public Domain"
        else:
            continue
        out.append({
            "id": f"commons:{page.get('pageid')}",
            "url": info.get("thumburl") or info.get("url"),
            "width": info.get("width"),
            "height": info.get("height"),
            "title": _plain(meta.get("ObjectName")) or page.get("title", "").removeprefix("File:").rsplit(".", 1)[0],
            "file_name": page.get("title", "").removeprefix("File:"),
            "creator": _plain(meta.get("Artist"))[:80],
            "license": lic,
            "source": "Wikimedia Commons",
            "landing_url": info.get("descriptionurl"),
        })
    return out


def search_openverse(query):
    params = urllib.parse.urlencode({
        "q": query, "license": "cc0,pdm", "category": "photograph",
        "aspect_ratio": "wide", "size": "large", "mature": "false", "page_size": 20,
    })
    results = json.loads(_get(f"{OPENVERSE_API}?{params}", timeout=15))["results"]
    return [{
        "id": r["id"],
        "url": r.get("url"),
        "width": r.get("width"),
        "height": r.get("height"),
        "title": r.get("title"),
        "creator": r.get("creator"),
        "license": "Public Domain" if r.get("license") == "pdm" else f"CC0 {r.get('license_version') or '1.0'}",
        "source": (r.get("source") or "").title(),
        "landing_url": r.get("foreign_landing_url") or r.get("url"),
    } for r in results if r.get("source") not in SMALL_PREVIEW_SOURCES]


def _unsplash_headers():
    return {"Authorization": f"Client-ID {os.environ['UNSPLASH_ACCESS_KEY']}", "Accept-Version": "v1"}


def search_unsplash(query, pages=3):
    """Up to 3 pages of 30, so used photos don't run the query dry. A new Unsplash app is in
    "demo" mode (50 requests an hour), enough for a few videos a day."""
    results = []
    for page in range(1, pages + 1):
        params = urllib.parse.urlencode({"query": query, "orientation": "landscape", "per_page": 30,
                                         "content_filter": "high", "page": page})
        data = json.loads(_get(f"{UNSPLASH_API}?{params}", timeout=20, headers=_unsplash_headers()))
        results += data["results"]
        if page >= data.get("total_pages", 0):
            break
    return [{
        "id": f"unsplash:{r['id']}",
        # Unsplash resizes on request; 2560 px wide, like the other sources.
        "url": f"{r['urls']['raw']}&w={DOWNLOAD_WIDTH}&q=85&fm=jpg",
        "width": r.get("width"),
        "height": r.get("height"),
        "title": " ".join(t for t in (r.get("alt_description"), r.get("description")) if t),
        # The slug is a description too, e.g. "a-cafe-with-a-view-of-the-sea-AbC123".
        "file_name": r.get("slug") or "",
        "creator": (r.get("user") or {}).get("name", ""),
        "license": "Unsplash License",
        "source": "Unsplash",
        "landing_url": (r.get("links") or {}).get("html"),
        "download_location": (r.get("links") or {}).get("download_location"),
    } for r in results]


def search_pexels(query):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    params = urllib.parse.urlencode({"query": query, "orientation": "landscape", "size": "large", "per_page": 40})
    photos = json.loads(_get(f"{PEXELS_API}?{params}", timeout=20, headers={"Authorization": key}))["photos"]
    return [{
        "id": f"pexels:{p['id']}",
        # Pexels resizes on request; 2560 px wide, like the Commons downloads.
        "url": f"{p['src']['original']}?auto=compress&cs=tinysrgb&w={DOWNLOAD_WIDTH}",
        "width": p.get("width"),
        "height": p.get("height"),
        "title": p.get("alt") or "",
        # The page URL ends in a description, e.g. /photo/cafe-terrace-by-the-sea-123/.
        "file_name": urllib.parse.urlparse(p.get("url", "")).path.replace("/", " "),
        "creator": p.get("photographer", ""),
        "license": "Pexels License",
        "source": "Pexels",
        "landing_url": p.get("url"),
    } for p in photos]


def search_pixabay(query):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    params = urllib.parse.urlencode({
        "key": key, "q": query[:100], "image_type": "photo", "orientation": "horizontal",
        "min_width": MIN_WIDTH, "safesearch": "true", "per_page": 50,
    })
    hits = json.loads(_get(f"{PIXABAY_API}?{params}", timeout=20))["hits"]
    out = []
    for h in hits:
        url = h.get("imageURL") or h.get("fullHDURL")  # only with full API access
        if not url:
            continue
        out.append({
            "id": f"pixabay:{h['id']}",
            "url": url,
            "width": h.get("imageWidth"),
            "height": h.get("imageHeight"),
            "title": h.get("tags", ""),
            "file_name": urllib.parse.urlparse(h.get("pageURL", "")).path.replace("/", " "),
            "creator": h.get("user", ""),
            "license": "Pixabay Content License",
            "source": "Pixabay",
            "landing_url": h.get("pageURL"),
        })
    if hits and not out:
        print("Pixabay: results found, but this key only gets 1280 px previews (needs full API access)")
    return out


KEYS = {"Unsplash": "UNSPLASH_ACCESS_KEY", "Pexels": "PEXELS_API_KEY", "Pixabay": "PIXABAY_API_KEY"}
SOURCES = [("Unsplash", search_unsplash), ("Pexels", search_pexels), ("Pixabay", search_pixabay),
           ("Commons", search_commons), ("Openverse", search_openverse)]


def on_scene(result, scene):
    """The file name or title must say the photo shows the scene."""
    names = [n for n in (result.get("file_name"), result.get("title")) if n]
    return not any(scenes.blocked(n) for n in names) and any(scenes.matches(n, scene) for n in names)


def usable(result, used_ids, scene):
    """Size metadata can be missing, so only reject what is known to be too small;
    the downloaded file is checked again."""
    if result["id"] in used_ids or not result.get("url") or not on_scene(result, scene):
        return False
    w, h = result.get("width") or 0, result.get("height") or 0
    if w and w < MIN_WIDTH:
        return False
    return not (w and h and w / h < MIN_RATIO)


def credit(result):
    """One line for the description, e.g. Background photo: "Title" by X (CC0 1.0) via Wikimedia Commons: <url>."""
    title = (result.get("title") or "Untitled").strip()
    by = f" by {result['creator']}" if result.get("creator") else ""
    via = f" via {result['source']}" if result.get("source") else ""
    line = f'Background photo: "{title}"{by} ({result["license"]}){via}: {result["landing_url"]}'
    return line.replace("<", "").replace(">", "")


def fetch(theme, used_ids, out_dir, seed, scene):
    """Download one image of the scene for the theme. Returns (path, info dict) or None."""
    rng = random.Random(seed)
    for name, search in SOURCES:
        if name in KEYS and not os.environ.get(KEYS[name]):
            print(f"{name}: no {KEYS[name]} secret, skipped")
            continue
        failures = 0
        for query in scenes.queries(theme, scene):
            try:
                found = search(query)
            except Exception as e:  # network or API error: try the next query
                print(f"{name} search failed for {query!r}: {e}")
                failures += 1
                if failures >= 2:  # the service is down; don't wait on every query
                    break
                continue
            results = [r for r in found if usable(r, used_ids, scene)]
            print(f"{name} {query!r}: {len(found)} copyright-free results, {len(results)} usable for {scene}")
            rng.shuffle(results)
            for result in results[:6]:
                try:
                    data = _get(result["url"], timeout=60)
                except Exception as e:
                    print(f"Download failed for {result['url']}: {e}")
                    continue
                path = Path(out_dir) / f"background_{re.sub(r'[^A-Za-z0-9-]', '_', str(result['id']))}"
                path.write_bytes(data)
                # Some sources only serve a small preview even when the original is large.
                try:
                    with Image.open(path) as img:
                        real_width, real_height = img.size
                except Exception:
                    real_width, real_height = 0, 1
                if real_width < MIN_DOWNLOADED_WIDTH or real_width / real_height < MIN_RATIO:
                    print(f"Skipped {result['url']}: {real_width}x{real_height}")
                    continue
                if not scenes.tone_ok(path, scene):
                    print(f"Skipped {result['url']}: not dark / cool enough for {scene}")
                    continue
                if result.get("download_location"):
                    # Unsplash's API guidelines ask apps to report each photo they use.
                    try:
                        _get(result["download_location"], timeout=20, headers=_unsplash_headers())
                    except Exception as e:
                        print(f"Unsplash download report failed: {e}")
                print(f"Background from {name} ({query!r}): {result.get('title')} - {result['landing_url']}")
                return path, {
                    "id": result["id"],
                    "query": query,
                    "scene": scene,
                    "title": result.get("title"),
                    "creator": result.get("creator"),
                    "license": result["license"],
                    "landing_url": result["landing_url"],
                    "image_url": result["url"],
                    "credit": credit(result),
                }
    return None
