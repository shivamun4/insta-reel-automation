"""9:16 Instagram Reel renderer using PIL, NumPy, and FFmpeg."""

import math
import os
import subprocess
import textwrap
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from stickman_renderer import (
    INK,
    draw_stickman_caption_card,
    draw_stickman_scene,
    make_paper_canvas,
)


THEMES = {
    "cosmic": {
        "bg_top": (10, 14, 38),
        "bg_mid": (28, 18, 66),
        "bg_bot": (8, 10, 24),
        "glow_a": (90, 140, 255),
        "glow_b": (195, 85, 255),
        "accent": (255, 214, 70),
        "badge_bg": (90, 140, 255, 55),
    },
    "cyber": {
        "bg_top": (6, 18, 28),
        "bg_mid": (10, 38, 52),
        "bg_bot": (5, 10, 18),
        "glow_a": (0, 230, 210),
        "glow_b": (55, 125, 255),
        "accent": (0, 245, 212),
        "badge_bg": (0, 230, 210, 50),
    },
    "editorial": {
        "bg_top": (18, 18, 22),
        "bg_mid": (36, 32, 42),
        "bg_bot": (12, 12, 16),
        "glow_a": (255, 175, 95),
        "glow_b": (130, 145, 220),
        "accent": (255, 210, 90),
        "badge_bg": (255, 190, 95, 50),
    },
    "crimson": {
        "bg_top": (28, 8, 14),
        "bg_mid": (55, 14, 26),
        "bg_bot": (12, 6, 10),
        "glow_a": (255, 70, 90),
        "glow_b": (255, 155, 65),
        "accent": (255, 215, 80),
        "badge_bg": (255, 70, 90, 55),
    },
}


CROSS_PLATFORM_FONTS = (
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/system/fonts/NotoSansDevanagari-VF.ttf",
    "/system/fonts/Roboto-Bold.ttf",
    "/system/fonts/DroidSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/NirmalaB.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)


def _load_font(path: str, fallback: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (path, fallback, *CROSS_PLATFORM_FONTS):
        if candidate and os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _build_base_gradient(width: int, height: int, theme: dict) -> np.ndarray:
    y_norm = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    top = np.array(theme["bg_top"], dtype=np.float32)
    mid = np.array(theme["bg_mid"], dtype=np.float32)
    bot = np.array(theme["bg_bot"], dtype=np.float32)

    upper = top * (1.0 - y_norm * 2.0) + mid * (y_norm * 2.0)
    lower = mid * (1.0 - (y_norm - 0.5) * 2.0) + bot * ((y_norm - 0.5) * 2.0)
    grad = np.where(y_norm < 0.5, upper, lower)
    return np.broadcast_to(grad, (height, width, 3)).copy()


def _make_radial_glow(width: int, height: int, color: tuple[int, int, int], radius: float) -> np.ndarray:
    """Build an oversized (2x) radial glow field so panning slices never wrap or seam."""
    gw, gh = width * 2, height * 2
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    dx = (xx / width - 1.0) * (width / height)
    dy = yy / height - 1.0
    dist = np.sqrt(dx * dx + dy * dy) / radius
    falloff = np.exp(-2.8 * dist * dist)[..., None]
    return falloff * np.array(color, dtype=np.float32)


def _make_vignette(width: int, height: int) -> Image.Image:
    vig = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(vig)
    for y in range(220):
        alpha = int(175 * (1.0 - y / 220.0) ** 1.4)
        draw.line([(0, y), (width, y)], fill=(5, 7, 12, alpha))
    for y in range(height - 340, height):
        alpha = int(205 * ((y - (height - 340)) / 340.0) ** 1.3)
        draw.line([(0, y), (width, y)], fill=(5, 7, 12, alpha))
    return vig


def _fit_cover_ken_burns(im: Image.Image, width: int, height: int, progress: float) -> np.ndarray:
    scale = 1.04 + 0.08 * progress
    sw, sh = im.size
    target_ratio = width / height
    src_ratio = sw / sh
    if src_ratio > target_ratio:
        crop_h = sh / scale
        crop_w = crop_h * target_ratio
    else:
        crop_w = sw / scale
        crop_h = crop_w / target_ratio
    cx = sw * (0.48 + 0.04 * progress)
    cy = sh * (0.50 - 0.02 * progress)
    x0 = max(0.0, min(sw - crop_w, cx - crop_w * 0.5))
    y0 = max(0.0, min(sh - crop_h, cy - crop_h * 0.5))
    cropped = im.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((width, height), Image.BILINEAR)
    arr = np.asarray(cropped, dtype=np.float32) * 0.58  # Darken slightly for crisp captions
    return arr


def _draw_caption_block(
    canvas: Image.Image,
    beat: dict,
    t: float,
    width: int,
    height: int,
    font_main: ImageFont.FreeTypeFont,
    font_label: ImageFont.FreeTypeFont,
    accent: tuple[int, int, int],
) -> None:
    draw = ImageDraw.Draw(canvas, "RGBA")
    text = (beat.get("display") or beat.get("spoken") or "").strip()
    highlight = (beat.get("highlight") or "").strip()
    scene_label = (beat.get("scene_label") or "").strip()

    elapsed = max(0.0, t - beat["t0"])
    fade = min(1.0, elapsed / 0.18)
    alpha_text = int(255 * fade)
    y_slide = int((1.0 - fade) * 16)

    wrapped = textwrap.wrap(text, width=22)[:3]
    line_heights = []
    max_w = 0
    for line in wrapped:
        bbox = draw.textbbox((0, 0), line, font=font_main)
        max_w = max(max_w, bbox[2] - bbox[0])
        line_heights.append((bbox[3] - bbox[1]) + 14)

    box_pad_x = 34
    box_pad_y = 26
    total_h = sum(line_heights) + box_pad_y * 2
    box_w = min(width - 72, max(320, max_w + box_pad_x * 2))

    # Position safely above Instagram bottom caption zone and clear of right-side icons
    center_x = int(width * 0.48)
    box_x0 = max(32, center_x - box_w // 2)
    box_y0 = int(height * 0.56) + y_slide
    box_x1 = box_x0 + box_w
    box_y1 = box_y0 + total_h

    if scene_label:
        draw.text(
            (box_x0 + 6, box_y0 - 30),
            scene_label,
            font=font_label,
            fill=(*accent, int(220 * fade)),
        )

    draw.rounded_rectangle(
        [box_x0, box_y0, box_x1, box_y1],
        radius=24,
        fill=(10, 12, 20, int(185 * fade)),
        outline=(255, 255, 255, int(45 * fade)),
        width=2,
    )

    cur_y = box_y0 + box_pad_y
    hl_lower = highlight.lower()
    for line, lh in zip(wrapped, line_heights):
        line_w = draw.textlength(line, font=font_main)
        cur_x = box_x0 + (box_w - line_w) / 2.0

        idx = line.lower().find(hl_lower) if hl_lower else -1
        # Only split highlight at space/boundary so Devanagari conjuncts/matras never break mid-word
        valid_split = False
        if idx >= 0:
            left_ok = idx == 0 or line[idx - 1] == " "
            end_idx = idx + len(highlight)
            right_ok = end_idx == len(line) or line[end_idx] == " "
            valid_split = left_ok and right_ok

        if valid_split:
            pre = line[:idx]
            mid = line[idx : idx + len(highlight)]
            post = line[idx + len(highlight) :]

            for seg, col in (
                (pre, (245, 247, 252, alpha_text)),
                (mid, (*accent, alpha_text)),
                (post, (245, 247, 252, alpha_text)),
            ):
                if seg:
                    draw.text((cur_x + 2, cur_y + 2), seg, font=font_main, fill=(0, 0, 0, int(190 * fade)))
                    draw.text((cur_x, cur_y), seg, font=font_main, fill=col)
                    cur_x += draw.textlength(seg, font=font_main)
        else:
            draw.text((cur_x + 2, cur_y + 2), line, font=font_main, fill=(0, 0, 0, int(190 * fade)))
            draw.text((cur_x, cur_y), line, font=font_main, fill=(245, 247, 252, alpha_text))
        cur_y += lh


def render_reel_video(
    script_data: dict,
    timed_beats: list[dict],
    audio_wav: str,
    total_duration: float,
    out_mp4: str,
    cover_jpg: str,
    config: dict,
    theme_name: str = "cosmic",
    language: str = "en",
) -> None:
    """Render 9:16 Reel video to out_mp4 and export a cover thumbnail to cover_jpg."""
    vcfg = config["video"]
    fcfg = config["fonts"]
    width = int(vcfg.get("width", 720))
    height = int(vcfg.get("height", 1280))
    fps = int(vcfg.get("fps", 30))
    crf = str(vcfg.get("crf", 20))
    preset = str(vcfg.get("preset", "medium"))
    audio_bitrate = str(vcfg.get("audio_bitrate", "192k"))

    is_stickman = theme_name == "stickman"
    theme = THEMES.get(theme_name, THEMES["cosmic"])
    total_frames = max(1, int(math.ceil(total_duration * fps)))

    is_hindi = language.startswith("hi")
    font_path = fcfg["hi_bold"] if is_hindi else fcfg["en_bold"]
    fallback = fcfg.get("fallback", "/system/fonts/DroidSans-Bold.ttf")
    font_main = _load_font(font_path, fallback, 38 if is_hindi else 42)
    hook_font_path = fcfg["hi_bold"] if is_hindi else fcfg.get("en_display", font_path)
    font_hook = _load_font(hook_font_path, fallback, 44 if is_hindi else 54)
    font_badge = _load_font(fcfg.get("en_bold", font_path), fallback, 20)
    font_label = _load_font(fcfg.get("en_bold", font_path), fallback, 18)
    font_prop = _load_font(fcfg.get("en_bold", font_path), fallback, 26)

    if is_stickman:
        paper_base = make_paper_canvas(width, height)
    else:
        base_grad = _build_base_gradient(width, height, theme)
        glow_a = _make_radial_glow(width, height, theme["glow_a"], 0.42)
        glow_b = _make_radial_glow(width, height, theme["glow_b"], 0.36)
        vignette = _make_vignette(width, height)

    # Preload optional per-beat images
    loaded_images: dict[str, Image.Image] = {}
    for b in timed_beats:
        img_path = b.get("image_path")
        if img_path and os.path.exists(img_path) and img_path not in loaded_images:
            loaded_images[img_path] = Image.open(img_path).convert("RGB")

    # Deterministic bokeh particles
    rng = np.random.default_rng(108)
    particles = [
        (
            float(rng.uniform(0.08, 0.92)),
            float(rng.uniform(0.10, 0.90)),
            float(rng.uniform(0.02, 0.07)),
            float(rng.uniform(3, 10)),
            int(rng.integers(35, 110)),
        )
        for _ in range(18)
    ]

    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-i",
        audio_wav,
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        crf,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        audio_bitrate,
        "-shortest",
        "-movflags",
        "+faststart",
        out_mp4,
    ]

    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    hook_title = (script_data.get("hook_title") or "").strip()
    badge_text = (script_data.get("badge") or "AUTO REEL").strip()
    accent = theme["accent"]

    cover_saved = False
    cover_frame_idx = min(total_frames - 1, int(fps * 1.0))

    try:
        for frame_idx in range(total_frames):
            t = frame_idx / fps
            active_beat_idx = len(timed_beats) - 1
            active_beat = timed_beats[-1]
            for b_idx, b in enumerate(timed_beats):
                if b["t0"] <= t < b["t1"]:
                    active_beat = b
                    active_beat_idx = b_idx
                    break

            if is_stickman:
                frame_img = paper_base.copy()
                overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay, "RGBA")

                # Top ink progress bar
                prog_total = min(1.0, t / max(0.1, total_duration))
                draw.rectangle([0, 0, width, 7], fill=(24, 27, 34, 30))
                draw.rectangle([0, 0, int(width * prog_total), 7], fill=(234, 88, 12, 240))

                # Top hand-drawn ink badge
                bw = int(draw.textlength(badge_text, font=font_badge)) + 34
                draw.rounded_rectangle([32, 36, 32 + bw, 76], radius=14, fill=(255, 224, 86, 235), outline=INK, width=3)
                draw.text((49, 44), badge_text, font=font_badge, fill=INK)

                # Hook title banner at top (always crisp in upper third for stickman explainer)
                if hook_title and t < 3.0:
                    hook_alpha = int(255 * min(1.0, (3.0 - t) / 0.45) * min(1.0, t / 0.22 + 0.25))
                    hook_lines = textwrap.wrap(hook_title, width=18)[:2]
                    hy = int(height * 0.13)
                    for hline in hook_lines:
                        hw = draw.textlength(hline, font=font_hook)
                        hb = draw.textbbox((0, 0), hline, font=font_hook)
                        hx = (width - hw) / 2.0
                        draw.rounded_rectangle(
                            [hx - 10, hy + (hb[3] - hb[1]) - 10, hx + hw + 10, hy + (hb[3] - hb[1]) + 4],
                            radius=6,
                            fill=(255, 224, 86, int(190 * hook_alpha / 255)),
                        )
                        draw.text((hx, hy), hline, font=font_hook, fill=(*INK, hook_alpha))
                        hy += (hb[3] - hb[1]) + 16

                # Stickman explainer character + prop + caption card
                draw_stickman_scene(overlay, active_beat, active_beat_idx, t, width, height, font_prop)
                draw_stickman_caption_card(
                    overlay, active_beat, t, width, height, font_main, font_label, active_beat_idx
                )
                frame_img = Image.alpha_composite(frame_img, overlay)
            else:
                img_path = active_beat.get("image_path")
                if img_path and img_path in loaded_images:
                    beat_dur = max(0.1, active_beat["t1"] - active_beat["t0"])
                    prog = min(1.0, max(0.0, (t - active_beat["t0"]) / beat_dur))
                    frame_arr = _fit_cover_ken_burns(loaded_images[img_path], width, height, prog)
                else:
                    ox_a = int(width * (0.5 + 0.18 * math.sin(t * 0.7)))
                    oy_a = int(height * (0.5 + 0.16 * math.cos(t * 0.5)))
                    ox_b = int(width * (0.5 - 0.18 * math.sin(t * 0.55)))
                    oy_b = int(height * (0.5 - 0.16 * math.cos(t * 0.65)))
                    ga = glow_a[oy_a : oy_a + height, ox_a : ox_a + width]
                    gb = glow_b[oy_b : oy_b + height, ox_b : ox_b + width]
                    pulse = 0.45 + 0.15 * math.sin(t * 1.4)
                    frame_arr = np.clip(base_grad + ga * pulse + gb * (0.55 - 0.15 * math.cos(t)), 0, 255)

                frame_img = Image.fromarray(frame_arr.astype(np.uint8), mode="RGB").convert("RGBA")
                frame_img = Image.alpha_composite(frame_img, vignette)

                # Draw all HUD, particles, hook, and captions on a clean RGBA overlay for true alpha blending
                overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay, "RGBA")

                # Floating bokeh particles
                if not (img_path and img_path in loaded_images):
                    for px, py, spd, rad, alpha in particles:
                        cy = ((py - t * spd) % 1.0) * height
                        cx = (px + 0.025 * math.sin(t * 1.2 + px * 10.0)) * width
                        draw.ellipse(
                            [cx - rad, cy - rad, cx + rad, cy + rad],
                            fill=(255, 255, 255, alpha),
                        )

                # Top progress bar
                prog_total = min(1.0, t / max(0.1, total_duration))
                draw.rectangle([0, 0, width, 6], fill=(255, 255, 255, 40))
                draw.rectangle([0, 0, int(width * prog_total), 6], fill=(*accent, 235))

                # Top badge pill
                badge_bbox = draw.textbbox((0, 0), badge_text, font=font_badge)
                bw = (badge_bbox[2] - badge_bbox[0]) + 34
                draw.rounded_rectangle([32, 36, 32 + bw, 76], radius=18, fill=theme["badge_bg"], outline=(*accent, 140), width=1)
                draw.text((49, 44), badge_text, font=font_badge, fill=(245, 247, 255, 235))

                # Opening hook title banner (first 2.8s)
                if hook_title and t < 2.8:
                    hook_alpha = int(255 * min(1.0, (2.8 - t) / 0.45) * min(1.0, t / 0.25 + 0.2))
                    hook_lines = textwrap.wrap(hook_title, width=18)[:2]
                    hy = int(height * 0.22)
                    for hline in hook_lines:
                        hw = draw.textlength(hline, font=font_hook)
                        hb = draw.textbbox((0, 0), hline, font=font_hook)
                        hx = (width - hw) / 2.0
                        draw.text((hx + 3, hy + 3), hline, font=font_hook, fill=(0, 0, 0, int(190 * hook_alpha / 255)))
                        draw.text((hx, hy), hline, font=font_hook, fill=(*accent, hook_alpha))
                        hy += (hb[3] - hb[1]) + 14

                # Kinetic caption block
                _draw_caption_block(
                    overlay,
                    active_beat,
                    t,
                    width,
                    height,
                    font_main,
                    font_label,
                    accent,
                )

                frame_img = Image.alpha_composite(frame_img, overlay)

            rgb_frame = frame_img.convert("RGB")
            if not cover_saved and frame_idx >= cover_frame_idx:
                rgb_frame.save(cover_jpg, quality=92)
                cover_saved = True

            proc.stdin.write(rgb_frame.tobytes())

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace")
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg render failed (code {ret}): {stderr_out[-1200:]}")
    finally:
        if proc.poll() is None:
            proc.kill()
