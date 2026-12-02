"""Daily themes from data/themes.json: cover text, YouTube title, description and tags."""
import json
import random
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
THEMES = DATA / "themes.json"
# Undated themes for the evening video, used in order; each has English fields and a "zh" block.
POOL = DATA / "themes_pool.json"

# Appended to every description; one is picked per day so the closing line varies.
CALLS_TO_ACTION = [
    "If this hour kept you company, leave a like and subscribe for a new lofi playlist every day. Tell us in the comments what you're doing while you listen.",
    "Subscribe for a fresh hour of lofi every day, and let us know in the comments what the weather is like where you are.",
    "A like and a subscribe help this little room reach more people. What are you working on today? Tell us below.",
    "New lofi playlist every day. Subscribe so you don't miss tomorrow's, and share what you're up to in the comments.",
    "Thanks for spending this hour here. Like, subscribe, and drop a comment with what you're listening from: your desk, your sofa, your train seat.",
    "If you'd like more slow hours like this one, subscribe. And tell us: coffee or tea today?",
]

CALLS_TO_ACTION_ZH = [
    "如果這一小時有陪到你，按個讚、訂閱頻道，每天都有新的 lofi 歌單。留言告訴我們你正在做什麼吧！",
    "訂閱頻道，每天一小時新的 lofi。也在留言區分享一下你那邊今天的天氣吧。",
    "按讚和訂閱能讓更多人找到這個小房間。你今天在忙什麼呢？留言跟我們說。",
    "每天都有新的 lofi 歌單，訂閱就不會錯過明天的。留言分享你現在在做什麼吧！",
    "謝謝你在這裡待了一小時。按讚、訂閱，留言告訴我們你在哪裡聽：書桌前、沙發上，還是通勤的路上？",
    "想要更多這樣的慢時光，就訂閱吧。也告訴我們：今天喝咖啡還是喝茶？",
]

CALLS_TO_ACTION_JA = [
    "この時間がそばにいられたら、高評価とチャンネル登録をお願いします。毎日新しい lofi プレイリストを届けます。いま何をしながら聴いているか、コメントで教えてください。",
    "チャンネル登録で、毎日新しい lofi が届きます。そちらの今日のお天気も、よかったらコメントで教えてください。",
    "高評価とチャンネル登録が、この小さな部屋をもっと多くの人に届けてくれます。今日は何をしていますか？コメントで教えてください。",
    "毎日新しい lofi プレイリストを公開しています。明日の分を見逃さないようにチャンネル登録を。いま何をしているか、コメントでシェアしてください。",
    "ここで過ごしてくれてありがとう。高評価・チャンネル登録、そしてどこで聴いているか（机、ソファ、電車の中…）コメントで教えてください。",
    "こんなゆっくりした時間がもっとほしい人は、チャンネル登録を。今日はコーヒー派？紅茶派？",
]

BASE_TAGS_JA = ["lofi", "作業用BGM", "勉強用BGM", "カフェBGM", "睡眠用BGM", "チル", "ローファイ", "リラックス 音楽", "集中 BGM", "lofi hip hop"]

BASE_TAGS_ZH = ["lofi", "lofi 中文", "讀書音樂", "放鬆音樂", "專注音樂", "純音樂", "lofi 歌單", "一小時 lofi", "chill beats"]

LABELS = {
    "en": {"tracklist": "Tracklist", "photo": "Background photo"},
    "zh": {"tracklist": "曲目", "photo": "背景照片"},
    "ja": {"tracklist": "曲リスト", "photo": "背景写真"},
}

# Added after each theme's own tags; YouTube allows about 500 characters in total.
BASE_TAGS = [
    "lofi", "lofi beats", "lofi hip hop", "chill beats", "instrumental lofi",
    "lofi no vocals", "study music", "relaxing music", "lofi playlist", "1 hour lofi",
]


def load():
    return json.loads(THEMES.read_text(encoding="utf-8"))


def load_pool():
    return json.loads(POOL.read_text(encoding="utf-8")) if POOL.exists() else []


def next_from_pool(pool, used_titles):
    """The first pool theme not used yet, or None when the pool has run out."""
    return next((t for t in pool if t["cover_title"] not in used_titles), None)


def pool_remaining(pool, used_titles):
    return sum(1 for t in pool if t["cover_title"] not in used_titles)


def localized(theme, lang):
    """The theme's text in one language ("zh", "ja" blocks); missing fields fall back to English."""
    if lang == "en":
        return theme
    return {**theme, **theme.get(lang, {})}


def for_date(themes, today):
    return next((t for t in themes if t["date"] == today.isoformat()), None)


def remaining(themes, today):
    """How many themes are scheduled after today."""
    return sum(1 for t in themes if t["date"] > today.isoformat())


def call_to_action(today, lang="en"):
    options = {"zh": CALLS_TO_ACTION_ZH, "ja": CALLS_TO_ACTION_JA}.get(lang, CALLS_TO_ACTION)
    return random.Random(today.toordinal()).choice(options)


def all_tags(theme, lang="en"):
    """The theme's own tags, then generic ones; Chinese and Japanese videos also keep the English tags."""
    own = theme["tags"]
    if lang in ("zh", "ja"):
        base = BASE_TAGS_ZH if lang == "zh" else BASE_TAGS_JA
        own = theme.get(lang, {}).get("tags", []) + base + theme["tags"]
    tags, length = [], 0
    for tag in own + BASE_TAGS:
        if tag.lower() in (t.lower() for t in tags) or length + len(tag) + 1 > 480:
            continue
        tags.append(tag)
        length += len(tag) + 1
    return tags


def fallback(today, evening=False):
    """Plain theme used when nothing is scheduled, so the video still ships."""
    when = "Evening" if evening else "Living Room"
    return {
        "cover_title": f"{when} Lofi",
        "cover_subtitle": f"a playlist for {today:%B %d}",
        "youtube_title": f"{when.lower()} lofi session • {today:%B %d, %Y} • 1 hour of chill beats",
        "description": (
            "Soft light in the living room, lofi beats on the speakers, and an hour with nowhere else to be.\n\n"
            "Instrumental lofi with no vocals for reading, working from home or a slow coffee break."
        ),
        "hashtags": ["#lofi", "#chillbeats", "#studymusic"],
        "tags": ["living room lofi"],
        "theme_note_zh": "（主題庫裡沒有可用的主題，使用備用的通用標題）",
        "zh": {
            "cover_title": "夜晚的 lofi" if evening else "客廳裡的 lofi",
            "cover_subtitle": f"{today.month} 月 {today.day} 日的歌單",
            "youtube_title": f"{'夜晚' if evening else '客廳'} lofi 時光 • {today:%Y/%m/%d} • 一小時放鬆純音樂",
            "description": "暖暖的燈光、喇叭裡的 lofi，還有一個小時哪裡都不用去。\n\n"
                           "一小時純音樂 lofi，沒有人聲，適合讀書、在家工作或慢慢喝杯咖啡。",
            "hashtags": ["#lofi", "#讀書音樂", "#放鬆音樂"],
            "tags": [],
        },
        "ja": {
            "cover_title": "夜の lofi" if evening else "カフェの lofi",
            "cover_subtitle": f"{today.month}月{today.day}日のプレイリスト",
            "youtube_title": f"{'夜' if evening else 'カフェ'}の lofi 🎧 {today:%Y/%m/%d}｜作業用・勉強用BGM",
            "description": "あたたかな灯り、スピーカーから流れる lofi、どこにも行かなくていい時間。\n\n"
                           "歌のないインスト lofi。勉強や在宅ワーク、ゆっくりコーヒーを飲む時間に。",
            "hashtags": ["#lofi", "#作業用BGM", "#勉強用BGM"],
            "tags": [],
        },
    }
