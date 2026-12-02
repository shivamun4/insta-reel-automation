#!/usr/bin/env python3
"""Main CLI orchestrator for the Instagram Reel Automation Pipeline."""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
EXAMPLE_CONFIG_PATH = os.path.join(BASE_DIR, "config.example.json")
EXAMPLE_QUEUE_PATH = os.path.join(BASE_DIR, "topics_queue.example.json")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from caption_generator import generate_reel_script  # noqa: E402
from trends_fetcher import fetch_indian_trending_topics  # noqa: E402
from tts_engine import build_voiceover_and_timings  # noqa: E402
from visual_renderer import render_reel_video  # noqa: E402


def load_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    if slug:
        return slug[:44]
    return f"hindi_reel_{abs(hash(text)) % 100000}"


def run_termux_cmd(cmd: list[str], input_text: str | None = None, timeout: int = 8) -> bool:
    try:
        res = subprocess.run(
            cmd,
            input=input_text,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        return res.returncode == 0
    except Exception:
        return False


def create_reel(
    topic: str,
    niche: str,
    language: str,
    theme: str,
    config: dict,
    script_json_path: str | None = None,
    copy_sdcard: bool = True,
    set_clipboard: bool = True,
    job_id: str | None = None,
    summary: str = "",
) -> dict:
    """Run the full Reel creation pipeline and return the manifest dict."""
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = slugify(topic)
    run_name = f"{ts}_{slug}"
    work_dir = os.path.join(config["paths"]["local_out_dir"], run_name)
    os.makedirs(work_dir, exist_ok=True)

    if script_json_path:
        script_data = load_json(script_json_path)
        if not script_data or not script_data.get("beats"):
            raise ValueError(f"Invalid script JSON: {script_json_path}")
        if "full_caption" not in script_data:
            tags = script_data.get("hashtags", [])
            cap = script_data.get("caption", "").strip()
            script_data["full_caption"] = f"{cap}\n\n{' '.join(tags)}".strip()
    else:
        script_data = generate_reel_script(
            topic=topic,
            niche=niche,
            language=language,
            config=config,
            summary=summary,
        )

    tts_cfg = config["tts"]
    voices = tts_cfg.get("voices", {})
    voice = voices.get(language, voices.get(tts_cfg.get("default_language", "en"), "en-US-AndrewMultilingualNeural"))

    master_wav, timed_beats, total_duration, voice_used = build_voiceover_and_timings(
        beats=script_data["beats"],
        work_dir=work_dir,
        voice=voice,
        rate=tts_cfg.get("rate", "+4%"),
        pause_sec=float(tts_cfg.get("pause_between_beats_sec", 0.22)),
        ambient_volume=float(tts_cfg.get("ambient_bed_volume", 0.09)),
        tts_config=tts_cfg,
        language=language,
        project_root=BASE_DIR,
    )
    script_data["beats"] = timed_beats

    out_mp4 = os.path.join(work_dir, f"{slug}.mp4")
    cover_jpg = os.path.join(work_dir, "cover.jpg")
    render_reel_video(
        script_data=script_data,
        timed_beats=timed_beats,
        audio_wav=master_wav,
        total_duration=total_duration,
        out_mp4=out_mp4,
        cover_jpg=cover_jpg,
        config=config,
        theme_name=theme,
        language=language,
    )

    caption_txt = os.path.join(work_dir, "caption.txt")
    with open(caption_txt, "w", encoding="utf-8") as f:
        f.write(script_data["full_caption"] + "\n")

    sdcard_path = None
    media_scanned = False
    sd_dir = config.get("paths", {}).get("sdcard_reels_dir")
    if copy_sdcard and sd_dir and os.path.exists("/sdcard"):
        try:
            os.makedirs(sd_dir, exist_ok=True)
            sdcard_path = os.path.join(sd_dir, f"{run_name}.mp4")
            shutil.copy2(out_mp4, sdcard_path)
            media_scanned = run_termux_cmd(["termux-media-scan", "-v", sdcard_path], timeout=10)
        except Exception:
            sdcard_path = None

    clipboard_ok = False
    if set_clipboard:
        clipboard_ok = run_termux_cmd(
            ["termux-clipboard-set"],
            input_text=script_data["full_caption"],
            timeout=12,
        )

    manifest = {
        "job_id": job_id,
        "topic": topic,
        "niche": niche,
        "language": language,
        "theme": theme,
        "voice": voice_used,
        "duration_sec": round(total_duration, 2),
        "local_mp4": out_mp4,
        "cover_jpg": cover_jpg,
        "sdcard_mp4": sdcard_path,
        "media_scanned": media_scanned,
        "caption_txt": caption_txt,
        "clipboard_ready": clipboard_ok,
        "full_caption": script_data["full_caption"],
        "instagram_package": config["instagram"]["package"],
        "beats": timed_beats,
        "created_at": datetime.datetime.now().isoformat(),
    }
    manifest_path = os.path.join(work_dir, "reel_manifest.json")
    manifest["manifest_path"] = manifest_path
    save_json(manifest_path, manifest)
    return manifest


def queue_trending_topics(config: dict, limit: int = 5, language: str = "hi", theme: str = "stickman") -> list[dict]:
    """Fetch live Indian trending topics and append unseen ones to topics_queue.json."""
    qpath = config["paths"]["queue_file"]
    queue = load_json(qpath, default=[])
    existing = {item.get("topic", "").strip().lower() for item in queue}
    trends = fetch_indian_trending_topics(limit=limit * 2)
    default_style = config.get("video", {}).get("visual_style", "stickman")
    themes = ["stickman"] if theme == "stickman" or default_style == "stickman" else ["crimson", "cosmic", "editorial", "cyber"]
    added = []
    for idx, t in enumerate(trends):
        if t["topic"].strip().lower() in existing:
            continue
        next_num = len(queue) + 1
        item = {
            "id": f"reel_{next_num:03d}",
            "topic": t["topic"],
            "summary": t.get("summary", ""),
            "source": t.get("source", ""),
            "niche": t.get("niche", "india_trending"),
            "language": language,
            "theme": theme if idx == 0 else themes[(next_num - 1) % len(themes)],
            "status": "pending",
            "reel_path": None,
            "sdcard_path": None,
            "manifest_path": None,
            "created_at": None,
            "posted_at": None,
        }
        queue.append(item)
        existing.add(t["topic"].strip().lower())
        added.append(item)
        if len(added) >= limit:
            break
    save_json(qpath, queue)
    return added


def handle_queue_next(config: dict, args) -> int:
    qpath = config["paths"]["queue_file"]
    queue = load_json(qpath, default=[])
    target = next((item for item in queue if item.get("status") == "pending"), None)
    if not target:
        added = queue_trending_topics(
            config,
            limit=3,
            language=args.language,
            theme=args.theme,
        )
        if not added:
            print(json.dumps({"status": "empty", "message": "No pending topics and unable to fetch trends"}))
            return 0
        queue = load_json(qpath, default=[])
        target = next((item for item in queue if item.get("status") == "pending"), None)

    manifest = create_reel(
        topic=target["topic"],
        niche=target.get("niche", "india_trending"),
        language=target.get("language", args.language),
        theme=target.get("theme", args.theme),
        config=config,
        copy_sdcard=not args.no_sdcard,
        set_clipboard=not args.no_clipboard,
        job_id=target["id"],
        summary=target.get("summary", ""),
    )

    target["status"] = "rendered"
    target["reel_path"] = manifest["local_mp4"]
    target["sdcard_path"] = manifest["sdcard_mp4"]
    target["manifest_path"] = manifest["manifest_path"]
    target["caption"] = manifest["full_caption"]
    target["created_at"] = manifest["created_at"]
    save_json(qpath, queue)

    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


def load_config() -> dict:
    path = CONFIG_PATH if os.path.exists(CONFIG_PATH) else EXAMPLE_CONFIG_PATH
    cfg = load_json(path)
    if not cfg:
        raise FileNotFoundError("Missing config.json and config.example.json")
    paths = cfg.setdefault("paths", {})
    for key in ("local_out_dir", "queue_file"):
        val = paths.get(key)
        if val and not os.path.isabs(val):
            paths[key] = os.path.join(BASE_DIR, val)
    qpath = paths.get("queue_file")
    if qpath and not os.path.exists(qpath) and os.path.exists(EXAMPLE_QUEUE_PATH):
        shutil.copy2(EXAMPLE_QUEUE_PATH, qpath)
    return cfg


def main() -> int:
    config = load_config()
    default_lang = config.get("tts", {}).get("default_language", "hi")
    default_theme = config.get("video", {}).get("visual_style", "stickman")

    parser = argparse.ArgumentParser(description="Instagram Reel Automation Pipeline")
    parser.add_argument("--topic", help="Topic for generating a new Reel")
    parser.add_argument("--niche", default="india_trending", help="Content niche (india_trending, science, tech, productivity, finance, facts, general)")
    parser.add_argument("--language", default=default_lang, help="Language code: hi, hi-f, en, en-in")
    parser.add_argument("--theme", default=default_theme, choices=["stickman", "cosmic", "cyber", "editorial", "crimson"], help="Visual theme")
    parser.add_argument("--script-json", help="Path to custom Reel script JSON")
    parser.add_argument("--next", action="store_true", help="Render the next pending item from topics_queue.json (auto-fetches India trends if empty)")
    parser.add_argument("--fetch-trends", type=int, nargs="?", const=5, metavar="N", help="Fetch live Indian trending topics into topics_queue.json")
    parser.add_argument("--trending-now", action="store_true", help="Fetch the top fresh Indian trending topic and render a Hindi Reel immediately")
    parser.add_argument("--add-topic", help="Add a new topic to topics_queue.json")
    parser.add_argument("--mark-posted", help="Mark a queue job ID (e.g. reel_001) as posted")
    parser.add_argument("--status", action="store_true", help="Show topics_queue.json status")
    parser.add_argument("--no-sdcard", action="store_true", help="Skip copying MP4 to /sdcard/Movies/InstaAutoReels")
    parser.add_argument("--no-clipboard", action="store_true", help="Skip copying caption to Android clipboard")
    args = parser.parse_args()

    qpath = config["paths"]["queue_file"]

    if args.status:
        queue = load_json(qpath, default=[])
        for item in queue:
            print(f"{item['id']} | {item['status']:8s} | {item.get('language','hi'):4s} | {item['niche']:14s} | {item['topic']}")
        return 0

    if args.fetch_trends:
        added = queue_trending_topics(config, limit=args.fetch_trends, language=args.language, theme=args.theme)
        print(json.dumps({"added_count": len(added), "items": added}, indent=2, ensure_ascii=False))
        return 0

    if args.trending_now:
        added = queue_trending_topics(config, limit=1, language=args.language, theme=args.theme)
        return handle_queue_next(config, args)

    if args.add_topic:
        queue = load_json(qpath, default=[])
        next_num = len(queue) + 1
        new_item = {
            "id": f"reel_{next_num:03d}",
            "topic": args.add_topic,
            "niche": args.niche,
            "language": args.language,
            "theme": args.theme,
            "status": "pending",
            "reel_path": None,
            "sdcard_path": None,
            "manifest_path": None,
            "created_at": None,
            "posted_at": None,
        }
        queue.append(new_item)
        save_json(qpath, queue)
        print(json.dumps(new_item, indent=2, ensure_ascii=False))
        return 0

    if args.mark_posted:
        queue = load_json(qpath, default=[])
        found = False
        for item in queue:
            if item["id"] == args.mark_posted:
                item["status"] = "posted"
                item["posted_at"] = datetime.datetime.now().isoformat()
                found = True
                break
        if not found:
            print(f"Job ID not found: {args.mark_posted}", file=sys.stderr)
            return 1
        save_json(qpath, queue)
        print(f"Marked {args.mark_posted} as posted.")
        return 0

    if args.next:
        return handle_queue_next(config, args)

    if args.topic or args.script_json:
        topic = args.topic
        if not topic and args.script_json:
            sdata = load_json(args.script_json) or {}
            topic = sdata.get("hook_title") or "Custom Reel"
        manifest = create_reel(
            topic=topic,
            niche=args.niche,
            language=args.language,
            theme=args.theme,
            config=config,
            script_json_path=args.script_json,
            copy_sdcard=not args.no_sdcard,
            set_clipboard=not args.no_clipboard,
        )
        print(json.dumps(manifest, indent=2, ensure_ascii=False))
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
