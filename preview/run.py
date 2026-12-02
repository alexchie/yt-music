"""TEMPORARY, removed before merge: Alex asked to see covers made from real photos.
For each allowed scene, searches photos with this PR's rules (one page per query to stay
inside Unsplash's 50 requests an hour), saves a contact sheet and renders en + ja covers."""
import io, json, os, re, shutil, sys
from pathlib import Path
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_background as fb, scenes, themes, make_video as mv

OUT = ROOT / "preview" / "out"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True, exist_ok=True)
fb_search_unsplash = fb.search_unsplash
fb.SOURCES = [(n, (lambda q: fb_search_unsplash(q, pages=1)) if n == "Unsplash" else f) for n, f in fb.SOURCES]

dated = {t["date"]: t for t in themes.load()}
pool = {t["cover_title"]: t for t in themes.load_pool()}
samples = [dated["2026-12-03"], dated["2026-12-24"], pool["Coffee Roastery"], dated["2026-12-12"],
           dated["2026-12-11"], dated["2026-12-21"]]
cfg = {"width": 1920, "height": 1080}
summary, k = {}, 0


def small(url):
    if "unsplash.com" in url:
        return re.sub(r"w=\d+", "w=480", url)
    return re.sub(r"/\d+px-", "/480px-", url) if "/thumb/" in url else url


for scene in scenes.ALLOWED_SCENES:
    seen, passed = set(), []
    for name, search in fb.SOURCES:
        if name in fb.KEYS and not os.environ.get(fb.KEYS[name]):
            continue
        for q in scenes.SCENES[scene]["queries"][:4]:
            try:
                found = search(q)
            except Exception as e:
                print(scene, name, q, "failed:", e)
                continue
            for r in found:
                if r["id"] not in seen:
                    seen.add(r["id"])
                    if fb.usable(r, set(), scene):
                        passed.append(r)
            print(f"{scene} {name} {q!r}: {len(found)} found, {len(passed)} passed so far")
        if len(passed) >= 20:
            break
    summary[scene] = len(passed)
    thumbs = []
    for i, r in enumerate(passed[:24]):
        try:
            im = Image.open(io.BytesIO(fb._get(small(r["url"]), timeout=60))).convert("RGB")
            im.thumbnail((480, 270))
            thumbs.append((i, im))
        except Exception as e:
            print("thumb failed", e)
    if thumbs:
        sheet = Image.new("RGB", (4 * 490, ((len(thumbs) + 3) // 4) * 300), (20, 20, 20))
        d = ImageDraw.Draw(sheet)
        for j, (i, im) in enumerate(thumbs):
            x, y = (j % 4) * 490, (j // 4) * 300
            sheet.paste(im, (x + 5, y + 5))
            d.text((x + 10, y + 278), f"#{i} {passed[i]['title'][:62]}", fill=(255, 255, 255))
        sheet.save(OUT / f"sheet_{scene}.jpg", quality=85)
    made = 0
    for r in passed:
        if made == 2:
            break
        try:
            p = OUT / "bg.tmp"
            p.write_bytes(fb._get(r["url"], timeout=120))
            with Image.open(p) as im:
                ok = im.width >= fb.MIN_DOWNLOADED_WIDTH
            if not ok or not scenes.tone_ok(p, scene):
                print("skipped (size/tone)", r["title"][:60])
                p.unlink()
                continue
            bg = mv.load_background(cfg, p)
            p.unlink()
        except Exception as e:
            print("download failed", e)
            continue
        t = samples[k % len(samples)]
        k += 1
        for lang in ("en", "ja"):
            loc = themes.localized(t, lang)
            mv.make_cover(bg, loc["cover_title"], loc["cover_subtitle"], OUT / f"{scene}_{made + 1}_{lang}.jpg", lang)
        (OUT / f"{scene}_{made + 1}_credit.txt").write_text(fb.credit(r) + "\n", encoding="utf-8")
        made += 1
(OUT / "summary.json").write_text(json.dumps(summary, indent=1))
print(summary)
# run 2026-12-02 08:38 UTC
