"""Build today's long music videos (one per entry in config.json "videos").

Videos already in data/history.json for today are skipped, so the workflow can run
several times a day (GitHub often starts scheduled runs hours late or drops them)
and only makes the ones still missing.

For each video: pick 15 random tracks (track_count_min/max in config.json) in random order -> crossfade them into one
audio file -> fetch a background photo -> draw a cover per language and one
"now playing" frame per track -> encode the video -> write a description file per
language (uploaded as separate YouTube videos) and record it in data/history.json.
The morning video uses today's theme from data/themes.json; the evening one takes
the next unused theme from data/themes_pool.json.

Usage: python scripts/make_video.py
"""
import datetime
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_background  # noqa: E402
import scenes  # noqa: E402
import themes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
# Chinese cover titles: LXGW WenKai TC (霞鶩文楷), a free OFL font (assets/fonts/OFL-LXGWWenKaiTC.txt).
ZH_COVER_FONT = "LXGWWenKaiTC-Bold.ttf"
# Japanese covers: Shippori Mincho (しっぽり明朝, OFL, assets/fonts/OFL-ShipporiMincho.txt), an elegant
# serif in the same spirit as the English cover's Cormorant Garamond; same layout as English.
JA_COVER_FONTS = {"title": "ShipporiMincho-SemiBold.ttf", "subtitle": "ShipporiMincho-Medium.ttf"}
HISTORY = ROOT / "data" / "history.json"
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
CJK_FONTS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msjh.ttc",
]
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(path):
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    return float(out)


def pick_tracks(cfg, tracks):
    """A random count of random tracks (count range from config), in random order."""
    lo = min(cfg["track_count_min"], len(tracks))
    hi = min(cfg["track_count_max"], len(tracks))
    return random.sample(tracks, random.randint(lo, hi))


def display_name(path):
    return re.sub(r"[_]+", " ", path.stem).strip()


def font(name, size, variation=None):
    f = ImageFont.truetype(str(FONTS / name), size)
    if variation:
        f.set_variation_by_name(variation)
    return f


def text_font(text, size, latin_name, variation=None):
    """Latin text uses the serif font; anything else falls back to a CJK font."""
    if all(ord(c) < 0x2000 for c in text):
        return font(latin_name, size, variation)
    for path in CJK_FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return font(latin_name, size, variation)


def fit(text, size, max_width, make_font):
    while size > 20:
        f = make_font(size)
        if f.getlength(text) <= max_width:
            return f
        size -= 4
    return make_font(size)


def draw_shadowed(base, xy, text, fnt, fill, anchor, shadow_alpha=150, blur=6):
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((xy[0] + 2, xy[1] + 3), text, font=fnt, fill=(0, 0, 0, shadow_alpha), anchor=anchor)
    base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(base).text(xy, text, font=fnt, fill=fill, anchor=anchor)


def pick_background(cfg, history):
    """The least recently used background, so every image appears once before any repeats."""
    images = sorted(p for p in (ROOT / cfg["backgrounds_dir"]).iterdir() if p.suffix.lower() in IMAGE_EXT)
    if not images:
        sys.exit(f"No images found in {cfg['backgrounds_dir']}")
    last_used = {h.get("background"): i for i, h in enumerate(history)}
    oldest = min(last_used.get(p.name, -1) for p in images)
    return random.choice([p for p in images if last_used.get(p.name, -1) == oldest])


def reuse_background(history, scene, work):
    """When no new photo is found: download again the least recently used earlier photo of the
    same scene (it passed the same checks), so the cover stays on-scene. None if there is none."""
    earlier = [h for h in history if h.get("cover_scene") == scene and h.get("background_source")]
    for h in sorted(earlier, key=lambda h: sum(1 for x in history if x.get("background") == h["background"]))[:3]:
        source = dict(h["background_source"])
        try:
            data = fetch_background._get(source["image_url"], timeout=60)
        except Exception as e:
            print(f"Could not download {source['image_url']} again: {e}")
            continue
        path = work / "background_reused"
        path.write_bytes(data)
        print(f"Reusing an earlier {scene} photo: {source['title']}")
        return {**source, "path": path}
    return None


def load_background(cfg, path):
    img = Image.open(path).convert("RGB")
    w, h = cfg["width"], cfg["height"]
    scale = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    left, top = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((left, top, left + w, top + h)).convert("RGBA")


def make_cover(bg, title, subtitle, out_path, lang="en"):
    w, h = bg.size
    img = bg.copy()
    # Soft dark glow in the centre so the text reads on the bright marble wall.
    glow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle(
        (w * 0.17, h * 0.33, w * 0.83, h * 0.67), radius=60, fill=(20, 16, 12, 120)
    )
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(50)))

    # CJK glyphs sit taller than the serif's, so they start smaller to clear the rule below.
    title_size = 170 if all(ord(c) < 0x2000 for c in title) else 128
    if lang == "ja":
        title_font = fit(title, 132, w * 0.78, lambda s: font(JA_COVER_FONTS["title"], s))
        sub_font = fit(subtitle, 56, w * 0.7, lambda s: font(JA_COVER_FONTS["subtitle"], s))
    else:
        title_font = fit(title, title_size, w * 0.78, lambda s: text_font(title, s, "CormorantGaramond.ttf", "SemiBold"))
        sub_font = fit(subtitle, 58, w * 0.7, lambda s: text_font(subtitle, s, "CormorantGaramond-Italic.ttf", "Medium Italic"))
    draw_shadowed(img, (w / 2, h * 0.47), title, title_font, (255, 248, 236, 255), "mm", 180, 10)
    line_y = h * 0.56
    ImageDraw.Draw(img).line((w / 2 - 70, line_y, w / 2 + 70, line_y), fill=(236, 214, 170, 230), width=2)
    draw_shadowed(img, (w / 2, h * 0.61), subtitle, sub_font, (245, 236, 220, 255), "mm", 160, 8)
    img.convert("RGB").save(out_path, quality=92)


def make_cover_zh(bg, title, hook, uses, out_path):
    """Chinese thumbnail: a big title in LXGW WenKai, a highlighted search hook ("聖誕 lofi")
    and the reasons people search for this music, all large enough to read at phone size."""
    w, h = bg.size
    img = bg.copy()
    # Darker, wider glow than the English cover: the text block is bigger.
    glow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle((w * 0.08, h * 0.22, w * 0.92, h * 0.80), radius=80, fill=(16, 12, 8, 150))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(60)))
    draw = ImageDraw.Draw(img)

    title_font = fit(title, 220, w * 0.86, lambda s: font(ZH_COVER_FONT, s))
    draw_shadowed(img, (w / 2, h * 0.42), title, title_font, (255, 248, 236, 255), "mm", 200, 12)

    # Hook in a warm pill, then the uses in cream, on one line under the title.
    hook_font = font(ZH_COVER_FONT, 92)
    uses_text = "・".join(uses)
    uses_font = font(ZH_COVER_FONT, 80)
    pad_x, gap = 44, 36
    hook_w = hook_font.getlength(hook) + pad_x * 2
    total = hook_w + gap + uses_font.getlength(uses_text)
    x0, cy = (w - total) / 2, h * 0.66
    pill = (x0, cy - 66, x0 + hook_w, cy + 66)
    shadow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((pill[0] + 3, pill[1] + 6, pill[2] + 3, pill[3] + 6), radius=66, fill=(0, 0, 0, 140))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(10)))
    draw.rounded_rectangle(pill, radius=66, fill=(242, 196, 110, 255))
    draw.text((x0 + hook_w / 2, cy), hook, font=hook_font, fill=(46, 30, 14, 255), anchor="mm")
    draw_shadowed(img, (x0 + hook_w + gap, cy), uses_text, uses_font, (255, 240, 214, 255), "lm", 190, 8)
    img.convert("RGB").save(out_path, quality=92)


def make_cover_zh_sentence(bg, title, sentence, out_path):
    """The A/B variant of the Chinese thumbnail: the theme title small in a warm pill on top,
    one full sentence (e.g. 聽了真的會放鬆的音樂) as the big text."""
    w, h = bg.size
    img = bg.copy()
    glow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle((w * 0.06, h * 0.24, w * 0.94, h * 0.78), radius=80, fill=(16, 12, 8, 150))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(60)))
    draw = ImageDraw.Draw(img)

    title_font = fit(title, 84, w * 0.6, lambda s: font(ZH_COVER_FONT, s))
    pad_x, cy = 44, h * 0.36
    pill_w = title_font.getlength(title) + pad_x * 2
    pill = ((w - pill_w) / 2, cy - 62, (w + pill_w) / 2, cy + 62)
    draw.rounded_rectangle(pill, radius=62, fill=(242, 196, 110, 255))
    draw.text((w / 2, cy), title, font=title_font, fill=(46, 30, 14, 255), anchor="mm")

    # Long sentences break at the comma onto two lines rather than shrinking too far.
    lines = [sentence]
    if font(ZH_COVER_FONT, 150).getlength(sentence) > w * 0.88 and "，" in sentence:
        head, tail = sentence.split("，", 1)
        lines = [head, tail]
    size = min(fit(line, 170, w * 0.88, lambda s: font(ZH_COVER_FONT, s)).size for line in lines)
    sentence_font = font(ZH_COVER_FONT, size)
    step = size * 1.2
    top = h * 0.60 - step * (len(lines) - 1) / 2
    for i, line in enumerate(lines):
        draw_shadowed(img, (w / 2, top + i * step), line, sentence_font, (255, 248, 236, 255), "mm", 200, 12)
    img.convert("RGB").save(out_path, quality=92)


def make_track_frame(bg, index, total, name, out_path):
    w, h = bg.size
    img = bg.copy()
    # Gentle dark gradient along the bottom for legibility.
    grad = Image.new("L", (1, h), 0)
    for y in range(h):
        t = max(0.0, (y - h * 0.62) / (h * 0.38))
        grad.putpixel((0, y), int(170 * t ** 1.6))
    shade = Image.new("RGBA", bg.size, (10, 8, 6, 255))
    shade.putalpha(grad.resize(bg.size))
    img.alpha_composite(shade)

    x = int(w * 0.045)
    label_font = font("CormorantGaramond-Italic.ttf", 40, "Medium Italic")
    name_font = fit(name, 64, w * 0.9, lambda s: text_font(name, s, "PlayfairDisplay.ttf", "Regular"))
    draw_shadowed(img, (x, h - 150), f"now playing  \u00b7  {index:02d} / {total:02d}", label_font,
                  (236, 214, 170, 255), "ls", 160, 5)
    draw_shadowed(img, (x, h - 72), name, name_font, (255, 250, 242, 255), "ls", 170, 6)
    img.convert("RGB").save(out_path, quality=92)


def build_audio(cfg, chosen, out_path):
    fade = cfg["crossfade_seconds"]
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error"]
    for path, _ in chosen:
        cmd += ["-i", str(path)]
    parts = [f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo[a{i}]" for i in range(len(chosen))]
    prev = "a0"
    for i in range(1, len(chosen)):
        out = "aout" if i == len(chosen) - 1 else f"x{i}"
        parts.append(f"[{prev}][a{i}]acrossfade=d={fade}:c1=tri:c2=tri[{out}]")
        prev = out
    if len(chosen) == 1:
        parts[0] = parts[0].replace("[a0]", "[aout]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(out_path)]
    run(cmd)


def timestamp(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-") or "video"


def pick_theme(video_cfg, today, dated, pool, used_titles):
    """First video: today's dated theme. The others: the next unused pool theme."""
    if not video_cfg.get("from_pool"):
        meta = themes.for_date(dated, today)
        if meta and meta["cover_title"] not in used_titles:
            return meta, True
    meta = themes.next_from_pool(pool, used_titles)
    if meta:
        return meta, True
    print(f"No theme left for the {video_cfg['id']} video, using fallback")
    return themes.fallback(today, evening=video_cfg.get("from_pool", False)), False


def make_one(cfg, today, slot, video_cfg, tracks, theme, scheduled, history, used_bg_ids, out_dir):
    """Encode one video and write a cover and description per language. Returns the history entry."""
    work = out_dir / "work" / video_cfg["id"]
    work.mkdir(parents=True, exist_ok=True)
    fade = cfg["crossfade_seconds"]
    chosen = pick_tracks(cfg, tracks)

    # Each track starts `fade` seconds before the previous one ends; the on-screen
    # title switches halfway through the crossfade.
    starts, t = [], 0.0
    for _, d in chosen:
        starts.append(t)
        t += d - fade
    total = t + fade
    switches = [0.0] + [s + fade / 2 for s in starts[1:]]
    names = [display_name(p) for p, _ in chosen]
    print(f"[{video_cfg['id']}] {len(chosen)} tracks, {total / 60:.1f} min | {theme['cover_title']}")

    # One copyright-free photo from the web for the theme; the bundled images
    # are only a fallback when nothing suitable is found.
    # The photo must show one of the allowed cover scenes (see scenes.py: a café with a view);
    # the bundled fallback images in backgrounds_dir show the same kind of place.
    # `slot` is the video's position in config.json "videos", so each video of the day gets
    # its own scene and photo search.
    slots = len(cfg["videos"])
    scene = scenes.scene_for(theme, today.toordinal() + slot)  # rotates by day and slot
    print(f"Cover scene: {scene} ({scenes.SCENES[scene]['zh']})")
    fetched = fetch_background.fetch(theme, used_bg_ids, work, today.toordinal() * 10 + len(used_bg_ids), scene)
    if fetched:
        background, background_source = fetched
        used_bg_ids.add(background_source["id"])
    else:
        background_source = reuse_background(history, scene, work)
        if background_source:
            background = background_source.pop("path")
        else:
            background = ROOT / cfg["backgrounds_dir"] / theme.get("background", "")
            if not background.is_file():
                background = pick_background(cfg, history)
    print(f"Background: {background_source['credit'] if background_source else background.name}")

    base = f"{today:%Y-%m-%d}_{video_cfg['id']}_{slug(theme['cover_title'])}"
    # A language other than English is only made when the theme has its own text for it, so a
    # Japanese upload never goes out with English text.
    langs = [lang for lang in cfg["languages"] if lang == "en" or lang in theme]
    for lang in sorted(set(cfg["languages"]) - set(langs)):
        print(f"::warning::Theme {theme['cover_title']!r} has no {lang!r} text; skipping the {lang} version")
    bg = load_background(cfg, background)
    # Chinese cover A/B test: keywords vs a full sentence, alternating by day and slot.
    zh_variant = scenes.zh_cover_variant(today, slot) if "zh" in langs else None
    zh_sentence = None if zh_variant != "sentence" else scenes.cover_sentence_zh(theme, scene, today.toordinal() * slots + slot)
    if zh_variant:
        print(f"Chinese cover: {zh_variant}{' - ' + zh_sentence if zh_sentence else ''}")
    covers = {}
    for lang in langs:
        loc = themes.localized(theme, lang)
        covers[lang] = out_dir / f"{base}_{lang}_cover.jpg"
        if lang == "zh":
            if zh_variant == "sentence":
                make_cover_zh_sentence(bg, loc["cover_title"], zh_sentence, covers[lang])
            else:
                hook, uses = scenes.cover_keywords_zh(theme, scene)
                make_cover_zh(bg, loc["cover_title"], hook, uses, covers[lang])
        else:
            make_cover(bg, loc["cover_title"], loc["cover_subtitle"], covers[lang], lang)

    frames = []
    for i, name in enumerate(names):
        frame = work / f"track_{i:02d}.jpg"
        make_track_frame(bg, i + 1, len(names), name, frame)
        frames.append(frame)

    # Image sequence for the concat demuxer: cover first, then one frame per track.
    # Both language versions share this video, which opens on the English cover;
    # each upload gets its own language's cover as the thumbnail.
    cover_s = cfg["cover_seconds"]
    segments = [(covers.get("en") or covers[langs[0]], cover_s)]
    for i, frame in enumerate(frames):
        start = max(switches[i], cover_s)
        end = switches[i + 1] if i + 1 < len(frames) else total
        segments.append((frame, end - start))
    concat = work / "frames.txt"
    concat.write_text(
        "".join(f"file '{p.as_posix()}'\nduration {d:.3f}\n" for p, d in segments)
        + f"file '{segments[-1][0].as_posix()}'\n",
        encoding="utf-8",
    )

    audio = work / "audio.m4a"
    build_audio(cfg, chosen, audio)

    video = out_dir / f"{base}.mp4"
    run([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-stats",
        "-f", "concat", "-safe", "0", "-i", str(concat), "-i", str(audio),
        "-map", "0:v", "-map", "1:a",
        "-vf", f"fps={cfg['fps']},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "22",
        # An explicit length instead of -shortest: newer ffmpeg versions can hang at
        # the end of a still-image concat when waiting for -shortest to trigger.
        "-c:a", "copy", "-t", f"{total:.3f}", "-movflags", "+faststart", str(video),
    ])

    hour, minute = map(int, video_cfg["publish"].split(":"))
    publish_at = datetime.datetime.combine(
        today, datetime.time(hour, minute), tzinfo=ZoneInfo(cfg["timezone"])
    ).isoformat()
    chapters = "\n".join(f"{timestamp(s)} {n}" for s, n in zip(switches, names))
    files, versions = [video.name], {}
    for lang in langs:
        loc = themes.localized(theme, lang)
        labels = themes.LABELS[lang]
        credit = background_source["credit"].replace("Background photo", labels["photo"], 1) if background_source else ""
        description = (
            f"{loc['description'].strip()}\n\n{themes.call_to_action(today, lang)}\n\n"
            f"{labels['tracklist']}\n{chapters}\n\n"
            + (f"{credit}\n\n" if credit else "")
            + " ".join(loc["hashtags"])
        )
        tags = themes.all_tags(theme, lang)
        desc_file = out_dir / f"{base}_{lang}_description.txt"
        desc_file.write_text(
            f"TITLE\n{loc['youtube_title']}\n\nDESCRIPTION\n{description}\n\nTAGS\n{', '.join(tags)}\n\n"
            f"LANGUAGE\n{lang}\n\nPUBLISH_AT\n{publish_at}\n",
            encoding="utf-8",
        )
        versions[lang] = {"youtube_title": loc["youtube_title"], "description": description, "tags": tags}
        files += [covers[lang].name, desc_file.name]

    print(f"Done: {video}")
    return {
        **theme,
        "date": today.isoformat(),
        "video": video_cfg["id"],
        "publish_at": publish_at,
        "description": versions["en"]["description"] if "en" in versions else "",
        "tags": versions["en"]["tags"] if "en" in versions else [],
        "versions": versions,
        "tracks": names,
        "background": background_source["image_url"] if background_source else background.name,
        "background_source": background_source,
        "cover_scene": scene,
        "zh_cover_variant": zh_variant,
        "zh_cover_sentence": zh_sentence,
        "duration_seconds": round(total),
        "files": files,
        "scheduled_theme": scheduled,
    }


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    today = datetime.datetime.now(ZoneInfo(cfg["timezone"])).date()
    music_dir = ROOT / cfg["music_dir"]
    out_dir = ROOT / cfg["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in music_dir.rglob("*") if p.suffix.lower() in AUDIO_EXT)
    if not files:
        sys.exit(f"No audio files found in {music_dir}")
    fade = cfg["crossfade_seconds"]
    tracks = [(p, d) for p in files if (d := duration(p)) > fade * 3]
    print(f"Music library: {len(files)} files")

    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    dated, pool = themes.load(), themes.load_pool()
    used_titles = {h["cover_title"] for h in history}
    used_bg_ids = {h["background_source"]["id"] for h in history if h.get("background_source")}

    made_today = {h["video"] for h in history if h.get("date") == today.isoformat()}
    for slot, video_cfg in enumerate(cfg["videos"]):
        if video_cfg["id"] in made_today:
            print(f"[{video_cfg['id']}] already made today, skipping")
            continue
        theme, scheduled = pick_theme(video_cfg, today, dated, pool, used_titles)
        entry = make_one(cfg, today, slot, video_cfg, tracks, theme, scheduled, history, used_bg_ids, out_dir)
        used_titles.add(theme["cover_title"])
        entry["library_size"] = len(files)
        entry["themes_remaining"] = themes.remaining(dated, today)
        entry["pool_remaining"] = themes.pool_remaining(pool, used_titles)
        history.append(entry)
        # Save after each video so a later failure keeps the record of the finished ones.
        HISTORY.parent.mkdir(exist_ok=True)
        HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
