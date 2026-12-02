"""2D Stickman Explainer scene & character renderer using PIL and NumPy."""

import math
import textwrap
import numpy as np
from PIL import Image, ImageDraw, ImageFont


PAPER_BG = (247, 243, 232)  # Warm cream sketch paper #F7F3E8
INK = (24, 27, 34)          # Deep charcoal ink #181B22
MUTED_INK = (98, 106, 122)
WHITE = (255, 255, 255)
YELLOW_MARKER = (255, 224, 86, 185)

BEAT_PALETTES = [
    {"hoodie": (234, 88, 12), "accent": (255, 210, 63), "pose": "hook"},      # Vibrant orange
    {"hoodie": (37, 99, 235), "accent": (96, 165, 250), "pose": "explain"},   # Cobalt blue
    {"hoodie": (124, 58, 237), "accent": (196, 181, 253), "pose": "think"},   # Indigo violet
    {"hoodie": (13, 148, 136), "accent": (94, 234, 212), "pose": "point"},    # Teal
    {"hoodie": (225, 29, 72), "accent": (253, 164, 175), "pose": "cta"},      # Crimson rose
]


def make_paper_canvas(width: int, height: int) -> Image.Image:
    """Pre-render warm tactile sketch-paper canvas with faint drafting grid and vignette."""
    rng = np.random.default_rng(77)
    noise = rng.normal(0.0, 3.2, (height, width, 1)).astype(np.float32)
    base = np.zeros((height, width, 3), dtype=np.float32)
    base[..., 0] = PAPER_BG[0]
    base[..., 1] = PAPER_BG[1]
    base[..., 2] = PAPER_BG[2]

    # Soft radial paper vignette
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    dx = (xx / width - 0.5) * 1.15
    dy = (yy / height - 0.45) * 1.1
    dist2 = dx * dx + dy * dy
    shade = np.clip(1.0 - 0.14 * dist2, 0.84, 1.0)[..., None]

    arr = np.clip(base * shade + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle graph-paper dot matrix
    step = 36
    for y in range(28, height - 20, step):
        for x in range(24, width - 16, step):
            draw.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(150, 144, 130, 55))

    return img


def _draw_thick_line(draw: ImageDraw.ImageDraw, p1, p2, width: int = 7, color=INK):
    draw.line([p1, p2], fill=color, width=width)
    r = width / 2.0
    for px, py in (p1, p2):
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color)


def _draw_prop(draw: ImageDraw.ImageDraw, pose: str, cx: int, cy: int, t: float, hoodie: tuple, accent: tuple, font_label: ImageFont.FreeTypeFont):
    """Draw hand-drawn explainer props beside the stickman."""
    bob = math.sin(t * 2.6) * 5.0
    px = cx + 145
    py = int(cy - 65 + bob)

    if pose == "hook":
        # Big comic exclamation / alert card with doodle bursts
        draw.rounded_rectangle([px - 56, py - 58, px + 62, py + 58], radius=16, fill=(255, 253, 245, 250), outline=INK, width=4)
        draw.rounded_rectangle([px - 50, py - 52, px + 56, py + 52], radius=12, fill=(*accent, 90))
        draw.text((px + 3, py - 2), "?!", font=font_label, fill=hoodie, anchor="mm")
        for ang in (-0.6, 0.0, 0.6):
            x0 = px + int(math.cos(ang) * 74)
            y0 = py + int(math.sin(ang) * 74)
            x1 = px + int(math.cos(ang) * 90)
            y1 = py + int(math.sin(ang) * 90)
            _draw_thick_line(draw, (x0, y0), (x1, y1), width=4, color=hoodie)

    elif pose == "explain":
        # Sketch whiteboard with rising trend line & highlight bars
        bx0, by0, bx1, by1 = px - 78, py - 58, px + 82, py + 54
        draw.rounded_rectangle([bx0 + 5, by0 + 6, bx1 + 5, by1 + 6], radius=12, fill=(24, 27, 34, 40))
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=12, fill=(255, 254, 249, 255), outline=INK, width=4)
        pts = [(bx0 + 20, by1 - 22), (bx0 + 52, by1 - 40), (bx0 + 88, by1 - 30), (bx1 - 18, by0 + 22)]
        for a, b in zip(pts, pts[1:]):
            _draw_thick_line(draw, a, b, width=5, color=hoodie)
        lx, ly = pts[-1]
        draw.ellipse([lx - 7, ly - 7, lx + 7, ly + 7], fill=accent, outline=INK, width=3)

    elif pose == "think":
        # Glowing lightbulb idea bubble
        draw.ellipse([px - 36, py - 46, px + 36, py + 26], fill=(255, 232, 102, 240), outline=INK, width=4)
        draw.rounded_rectangle([px - 18, py + 20, px + 18, py + 42], radius=6, fill=(210, 214, 224, 255), outline=INK, width=3)
        for ang in (-2.2, -1.57, -0.9, -0.2, 3.3):
            x0 = px + int(math.cos(ang) * 48)
            y0 = py - 10 + int(math.sin(ang) * 48)
            x1 = px + int(math.cos(ang) * 64)
            y1 = py - 10 + int(math.sin(ang) * 64)
            _draw_thick_line(draw, (x0, y0), (x1, y1), width=4, color=(234, 179, 8))

    elif pose == "point":
        # Magnifying glass / target focus badge
        draw.ellipse([px - 42, py - 42, px + 42, py + 42], fill=(232, 248, 245, 255), outline=INK, width=5)
        draw.ellipse([px - 22, py - 22, px + 22, py + 22], fill=(*hoodie, 50), outline=hoodie, width=3)
        _draw_thick_line(draw, (px + 30, py + 30), (px + 62, py + 62), width=9, color=INK)

    else:  # cta
        # Save / Follow sticky note badge
        draw.rounded_rectangle([px - 84, py - 50, px + 88, py + 50], radius=12, fill=(255, 235, 120, 255), outline=INK, width=4)
        draw.text((px + 2, py - 15), "SAVE", font=font_label, fill=INK, anchor="mm")
        draw.text((px + 2, py + 17), "+ FOLLOW", font=font_label, fill=hoodie, anchor="mm")


def draw_stickman_scene(
    canvas: Image.Image,
    beat: dict,
    beat_idx: int,
    t: float,
    width: int,
    height: int,
    font_prop: ImageFont.FreeTypeFont,
) -> None:
    """Draw expressive 2D Stickman character, ground shadow, and contextual prop."""
    draw = ImageDraw.Draw(canvas, "RGBA")
    pal = BEAT_PALETTES[beat_idx % len(BEAT_PALETTES)]
    pose = beat.get("pose") or pal["pose"]
    hoodie = pal["hoodie"]
    accent = pal["accent"]

    # Ground line & stage area (middle zone, safely between hook title and caption box)
    ground_y = int(height * 0.56)
    cx = int(width * 0.36)
    bob = math.sin(t * 3.0) * 4.0
    gesture = math.sin(t * 4.2) * 10.0

    # Hand-drawn sketchy horizon line
    draw.line([(48, ground_y), (width - 48, ground_y)], fill=(24, 27, 34, 150), width=4)
    # Soft floor shadow under stickman
    draw.ellipse([cx - 58, ground_y - 9, cx + 58, ground_y + 11], fill=(24, 27, 34, 38))

    # Skeleton anchor points
    hip_y = ground_y - 78 + bob * 0.5
    shoulder_y = hip_y - 92
    head_cy = shoulder_y - 52
    head_r = 44

    # Legs + simple sneakers
    left_foot = (cx - 32, ground_y - 2)
    right_foot = (cx + 34, ground_y - 2)
    if pose == "point":
        right_foot = (cx + 46, ground_y - 2)
    _draw_thick_line(draw, (cx - 12, hip_y), left_foot, width=8, color=INK)
    _draw_thick_line(draw, (cx + 12, hip_y), right_foot, width=8, color=INK)
    # Sneakers
    draw.rounded_rectangle([left_foot[0] - 18, left_foot[1] - 12, left_foot[0] + 10, left_foot[1] + 2], radius=6, fill=WHITE, outline=INK, width=3)
    draw.rounded_rectangle([right_foot[0] - 10, right_foot[1] - 12, right_foot[0] + 22, right_foot[1] + 2], radius=6, fill=WHITE, outline=INK, width=3)

    # Hoodie torso (2D cel-shaded capsule)
    torso_poly = [
        (cx - 28, shoulder_y + 4),
        (cx + 28, shoulder_y + 4),
        (cx + 34, hip_y + 8),
        (cx - 34, hip_y + 8),
    ]
    draw.polygon(torso_poly, fill=hoodie)
    # Subtle cel shadow on left edge
    draw.polygon([(cx - 28, shoulder_y + 4), (cx - 12, shoulder_y + 4), (cx - 14, hip_y + 8), (cx - 34, hip_y + 8)], fill=(max(0, hoodie[0] - 32), max(0, hoodie[1] - 28), max(0, hoodie[2] - 24)))
    for a, b in zip(torso_poly, torso_poly[1:] + [torso_poly[0]]):
        _draw_thick_line(draw, a, b, width=5, color=INK)
    # Hoodie drawstrings
    draw.line([(cx - 7, shoulder_y + 10), (cx - 9, shoulder_y + 38)], fill=WHITE, width=3)
    draw.line([(cx + 7, shoulder_y + 10), (cx + 9, shoulder_y + 38)], fill=WHITE, width=3)

    # Arms based on beat pose
    l_shoulder = (cx - 26, shoulder_y + 14)
    r_shoulder = (cx + 26, shoulder_y + 14)

    if pose == "hook":
        l_elbow = (cx - 64, shoulder_y + 22)
        l_hand = (cx - 72, shoulder_y - 18 + gesture)
        r_elbow = (cx + 66, shoulder_y + 10)
        r_hand = (cx + 96, shoulder_y - 26 - gesture * 0.6)
    elif pose == "explain":
        l_elbow = (cx - 52, shoulder_y + 46)
        l_hand = (cx - 30, hip_y + 2)
        r_elbow = (cx + 68, shoulder_y + 16)
        r_hand = (cx + 108, shoulder_y - 10 + gesture * 0.5)
    elif pose == "think":
        l_elbow = (cx - 50, shoulder_y + 44)
        l_hand = (cx - 22, hip_y + 4)
        r_elbow = (cx + 52, shoulder_y + 24)
        r_hand = (cx + 20, head_cy + 34 + gesture * 0.2)
    elif pose == "point":
        l_elbow = (cx - 54, shoulder_y + 38)
        l_hand = (cx - 48, hip_y - 6)
        r_elbow = (cx + 72, shoulder_y + 8)
        r_hand = (cx + 114, shoulder_y - 6 + gesture * 0.5)
    else:  # cta
        l_elbow = (cx - 62, shoulder_y + 12)
        l_hand = (cx - 80, shoulder_y - 28 + gesture * 0.8)
        r_elbow = (cx + 64, shoulder_y + 8)
        r_hand = (cx + 94, shoulder_y - 30 - gesture * 0.8)

    for s, e, h in ((l_shoulder, l_elbow, l_hand), (r_shoulder, r_elbow, r_hand)):
        _draw_thick_line(draw, s, e, width=8, color=INK)
        _draw_thick_line(draw, e, h, width=8, color=INK)
        draw.ellipse([h[0] - 9, h[1] - 9, h[0] + 9, h[1] + 9], fill=WHITE, outline=INK, width=4)

    # Clean white circular head + ink border + expressive face
    draw.ellipse(
        [cx - head_r, head_cy - head_r, cx + head_r, head_cy + head_r],
        fill=WHITE,
        outline=INK,
        width=5,
    )

    # Eyes & eyebrows
    eye_y = head_cy - 4
    ex_off = 14 if pose != "explain" else 16
    draw.ellipse([cx - ex_off - 4, eye_y - 6, cx - ex_off + 4, eye_y + 6], fill=INK)
    draw.ellipse([cx + ex_off - 4, eye_y - 6, cx + ex_off + 4, eye_y + 6], fill=INK)

    if pose == "hook":
        # Raised shocked eyebrows + O mouth
        draw.arc([cx - 24, eye_y - 22, cx - 6, eye_y - 10], 190, 350, fill=INK, width=3)
        draw.arc([cx + 6, eye_y - 22, cx + 24, eye_y - 10], 190, 350, fill=INK, width=3)
        draw.ellipse([cx - 8, head_cy + 12, cx + 8, head_cy + 26], outline=INK, width=3)
    elif pose == "think":
        # One tilted brow + thoughtful line mouth
        draw.line([(cx - 22, eye_y - 14), (cx - 6, eye_y - 16)], fill=INK, width=3)
        draw.line([(cx + 6, eye_y - 18), (cx + 22, eye_y - 12)], fill=INK, width=3)
        draw.line([(cx - 10, head_cy + 18), (cx + 12, head_cy + 16)], fill=INK, width=3)
    else:
        # Confident brows + expressive smile
        draw.line([(cx - 22, eye_y - 16), (cx - 6, eye_y - 14)], fill=INK, width=3)
        draw.line([(cx + 6, eye_y - 14), (cx + 22, eye_y - 16)], fill=INK, width=3)
        draw.arc([cx - 14, head_cy + 8, cx + 14, head_cy + 26], 15, 165, fill=INK, width=3)

    _draw_prop(draw, pose, cx, int(shoulder_y), t, hoodie, accent, font_prop)


def draw_stickman_caption_card(
    canvas: Image.Image,
    beat: dict,
    t: float,
    width: int,
    height: int,
    font_main: ImageFont.FreeTypeFont,
    font_label: ImageFont.FreeTypeFont,
    beat_idx: int,
) -> None:
    """Draw clean ink-bordered explainer caption card with yellow highlighter marker sweep."""
    draw = ImageDraw.Draw(canvas, "RGBA")
    text = (beat.get("display") or beat.get("spoken") or "").strip()
    highlight = (beat.get("highlight") or "").strip()
    scene_label = (beat.get("scene_label") or "").strip()
    pal = BEAT_PALETTES[beat_idx % len(BEAT_PALETTES)]

    elapsed = max(0.0, t - beat["t0"])
    fade = min(1.0, elapsed / 0.16)
    y_slide = int((1.0 - fade) * 14)

    wrapped = textwrap.wrap(text, width=22)[:3]
    line_heights = []
    max_w = 0
    for line in wrapped:
        bbox = draw.textbbox((0, 0), line, font=font_main)
        max_w = max(max_w, int(draw.textlength(line, font=font_main)))
        line_heights.append((bbox[3] - bbox[1]) + 14)

    box_pad_x = 32
    box_pad_y = 24
    total_h = sum(line_heights) + box_pad_y * 2
    box_w = min(width - 72, max(340, max_w + box_pad_x * 2))

    box_x0 = (width - box_w) // 2
    box_y0 = int(height * 0.62) + y_slide
    box_x1 = box_x0 + box_w
    box_y1 = box_y0 + total_h

    if scene_label:
        # Sticky-tab label above card
        tab_w = int(draw.textlength(scene_label, font=font_label)) + 24
        draw.rounded_rectangle(
            [box_x0 + 8, box_y0 - 32, box_x0 + 8 + tab_w, box_y0 - 4],
            radius=8,
            fill=(*pal["hoodie"], int(235 * fade)),
            outline=(*INK, int(230 * fade)),
            width=2,
        )
        draw.text(
            (box_x0 + 20, box_y0 - 27),
            scene_label,
            font=font_label,
            fill=(255, 255, 255, int(250 * fade)),
        )

    # Hard comic drop shadow + warm white card
    draw.rounded_rectangle(
        [box_x0 + 6, box_y0 + 7, box_x1 + 6, box_y1 + 7],
        radius=18,
        fill=(24, 27, 34, int(55 * fade)),
    )
    draw.rounded_rectangle(
        [box_x0, box_y0, box_x1, box_y1],
        radius=18,
        fill=(255, 253, 247, int(248 * fade)),
        outline=(*INK, int(240 * fade)),
        width=4,
    )

    cur_y = box_y0 + box_pad_y
    hl_lower = highlight.lower()
    for line, lh in zip(wrapped, line_heights):
        line_w = draw.textlength(line, font=font_main)
        cur_x = box_x0 + (box_w - line_w) / 2.0

        idx = line.lower().find(hl_lower) if hl_lower else -1
        valid_split = False
        if idx >= 0:
            left_ok = idx == 0 or line[idx - 1] == " "
            end_idx = idx + len(highlight)
            right_ok = end_idx == len(line) or line[end_idx] == " "
            valid_split = left_ok and right_ok

        if valid_split:
            pre = line[:idx]
            mid = line[idx : idx + len(highlight)]
            pre_w = draw.textlength(pre, font=font_main) if pre else 0.0
            mid_w = draw.textlength(mid, font=font_main)
            # Highlighter marker sweep behind keyword
            sweep_prog = min(1.0, elapsed / 0.28)
            mx0 = cur_x + pre_w - 6
            mx1 = mx0 + (mid_w + 12) * sweep_prog
            draw.rounded_rectangle(
                [mx0, cur_y + 4, mx1, cur_y + lh - 6],
                radius=7,
                fill=(YELLOW_MARKER[0], YELLOW_MARKER[1], YELLOW_MARKER[2], int(YELLOW_MARKER[3] * fade)),
            )

        # Draw full unbroken line in deep charcoal ink so HarfBuzz Devanagari shaping is 100% intact
        draw.text((cur_x, cur_y), line, font=font_main, fill=(*INK, int(255 * fade)))
        cur_y += lh
