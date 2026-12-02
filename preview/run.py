"""TEMPORARY, removed before merge: Alex asked to see covers made from real photos.
Searches café-with-a-view photos with this PR's rules, saves a contact sheet of what
passes, and renders English + Japanese covers on the first few."""
import io, json, re, sys
from pathlib import Path
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_background as fb, scenes, themes, make_video as mv

OUT = ROOT / "preview" / "out"
import shutil
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True, exist_ok=True)
seen, passed, rejected = set(), [], []
for name, search in fb.SOURCES:
    if name in fb.KEYS and not __import__("os").environ.get(fb.KEYS[name]):
        print(name, "no key, skipped")
        continue
    for q in scenes.SCENES["cafe_view"]["queries"]:
        try:
            found = search(q)
        except Exception as e:
            print(name, q, "failed:", e)
            continue
        for r in found:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            r["query"] = q
            (passed if fb.usable(r, set(), "cafe_view") else rejected).append(r)
        print(f"{name} {q!r}: {len(found)}")
print("passed", len(passed), "rejected", len(rejected))
(OUT / "candidates.json").write_text(json.dumps({
    "passed": passed,
    "rejected": [{k: r.get(k) for k in ("id", "title", "file_name", "width", "height")} for r in rejected],
}, ensure_ascii=False, indent=1), encoding="utf-8")


def small(url):
    return re.sub(r"/\d+px-", "/480px-", url) if "/thumb/" in url else url


thumbs = []
for i, r in enumerate(passed[:40]):
    try:
        im = Image.open(io.BytesIO(fb._get(small(r["url"]), timeout=60))).convert("RGB")
        im.thumbnail((480, 270))
        thumbs.append((i, im))
    except Exception as e:
        print("thumb failed", r["url"], e)
if thumbs:
    cols = 4
    sheet = Image.new("RGB", (cols * 490, ((len(thumbs) + cols - 1) // cols) * 300), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    for k, (i, im) in enumerate(thumbs):
        x, y = (k % cols) * 490, (k // cols) * 300
        sheet.paste(im, (x + 5, y + 5))
        d.text((x + 10, y + 278), f"#{i} {passed[i]['title'][:62]}", fill=(255, 255, 255))
    sheet.save(OUT / "candidates_sheet.jpg", quality=85)

dated = {t["date"]: t for t in themes.load()}
pool = {t["cover_title"]: t for t in themes.load_pool()}
samples = [dated["2026-12-03"], dated["2026-12-24"], pool["Coffee Roastery"], dated["2026-12-12"]]
cfg = {"width": 1920, "height": 1080}
made = 0
for r in passed:
    if made == len(samples):
        break
    try:
        p = OUT / "bg.tmp"
        p.write_bytes(fb._get(r["url"], timeout=120))
        with Image.open(p) as im:
            if im.width < fb.MIN_DOWNLOADED_WIDTH:
                p.unlink()
                continue
        bg = mv.load_background(cfg, p)
        p.unlink()
    except Exception as e:
        print("download failed", r["url"], e)
        continue
    t = samples[made]
    for lang in ("en", "ja"):
        loc = themes.localized(t, lang)
        mv.make_cover(bg, loc["cover_title"], loc["cover_subtitle"], OUT / f"{made + 1}_{lang}_cover.jpg", lang)
    (OUT / f"{made + 1}_credit.txt").write_text(fb.credit(r) + "\n", encoding="utf-8")
    made += 1
print("covers made:", made)
