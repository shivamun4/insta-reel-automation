# Insta-Reel-Automation

> End-to-end automated 9:16 Instagram Reel generation & multi-channel publishing pipeline (Hindi/English neural voiceover, HarfBuzz Devanagari kinetic captions, FFmpeg video synthesis, live Indian trend ingestion, and headless/in-app browser & Android UI autoposting).

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FFmpeg](https://img.shields.io/badge/FFmpeg-H.264%20%2F%20AAC-007808?logo=ffmpeg&logoColor=white)
![Pillow](https://img.shields.io/badge/Pillow-HarfBuzz%20%2F%20raqm-4B8BBE)
![TTS](https://img.shields.io/badge/Voice-Cartesia%20Sonic%203.6%20%2B%20Edge--TTS-6C47FF)
![License](https://img.shields.io/badge/License-MIT-black)

---

## System Architecture Graph

```mermaid
flowchart TD
    A["Trigger: CLI / Daily Cron (10:00 AM IST)"] --> B{"Pending Job in<br/>topics_queue.json?"}
    B -- Yes --> D["Load Job Metadata<br/>(topic, niche, lang, theme)"]
    B -- No --> C["trends_fetcher.py<br/>Google News IN (hi) + Trends IN RSS"]
    C --> D

    D --> E{"LLM Key Present?<br/>GEMINI / OPENAI"}
    E -- Yes --> F["LLM JSON Beat Planner<br/>(5-6 beats, caption, tags)"]
    E -- No --> G["Deterministic Script Engine<br/>(Hindi/English + Niche Hashtags)"]

    F --> H["tts_engine.py<br/>Voice Synthesis"]
    G --> H

    H --> I{"CARTESIA_API_KEY<br/>Configured?"}
    I -- Yes --> J["Cartesia Sonic 3.6<br/>Rohan (Hindi) / Custom Voice"]
    I -- No / Error --> K["Edge-TTS (IPv4-Pinned)<br/>hi-IN-Madhur / en-US-Andrew"]

    J --> L["ffprobe Beat Timing +<br/>FFmpeg Ambient Bed Mixer"]
    K --> L

    L --> M["visual_renderer.py + stickman_renderer.py<br/>2D Stickman Explainer / Nebula (720x1280 9:16)"]
    M --> N["Output Artifacts<br/>out/&lt;run&gt;/&lt;slug&gt;.mp4 + cover.jpg + manifest.json"]

    N --> O{"Publishing Target"}
    O -- "Browser Mode (Primary)" --> P["browser_mcp (Desktop WebView)<br/>instagram.com -> Verify Account -> Upload -> Share"]
    O -- "Android App Mode (Fallback)" --> Q["android_automation_mcp<br/>com.instagram.android -> Switch Account -> Share"]

    P --> R["Mark Job 'posted'<br/>in topics_queue.json"]
    Q --> R
```

---

## Publishing Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Cron as Scheduler (10:00 AM IST)
    participant Pipe as reel_pipeline.py
    participant TTS as Cartesia / Edge-TTS
    participant FF as PIL + FFmpeg
    participant Web as In-App Browser (Desktop)
    participant IG as instagram.com

    Cron->>Pipe: Run --next --language hi --niche india_trending
    Pipe->>TTS: Synthesize beat_00..beat_0N audio
    TTS-->>Pipe: Raw WAV/MP3 + exact ffprobe durations (t0, t1)
    Pipe->>FF: Stream RGB frames + master_audio.wav
    FF-->>Pipe: H.264/AAC 9:16 MP4 + cover.jpg + reel_manifest.json

    Cron->>Web: Open https://www.instagram.com/ (Desktop Mode)
    Web->>IG: Read Profile link (verify target_username)
    alt Account mismatch or logged out
        Web-->>Cron: ABORT safely (never post to wrong account)
    else Target account verified
        Web->>IG: Create -> Post -> browser_upload_file(.mp4)
        Web->>IG: Dismiss Reels modal (OK) -> Crop (9:16) -> Next -> Next
        Web->>IG: Fill "Add a caption..." -> Click Share
        IG-->>Web: 200 OK (/api/v1/media/configure_to_clips/) -> "Your reel has been shared."
        Cron->>Pipe: Run --mark-posted <job_id>
    end
```

---

## Job Queue State Machine

```mermaid
stateDiagram-v2
    [*] --> pending : "--add-topic or --fetch-trends"
    pending --> rendered : "--next / --trending-now (MP4 + manifest created)"
    rendered --> posted : "Publish confirmed -> --mark-posted <id>"
    posted --> [*]
```

---

## Core Modules

| Module | Responsibility | Key Tech |
| :--- | :--- | :--- |
| [`dashboard/server.py`](dashboard/server.py) & [`dashboard/index.html`](dashboard/index.html) | Interactive dark node-graph workflow dashboard (`RESEARCH & WRITE` / `MAKE THE VIDEO` / `POST & LEARN`) + live terminal log viewer | Python `http.server`, SVG, HTML/CSS/JS |
| [`scripts/reel_pipeline.py`](scripts/reel_pipeline.py) | CLI orchestrator, queue management, manifest generation, Termux gallery/clipboard prep | Python `argparse`, `json`, `subprocess` |
| [`scripts/trends_fetcher.py`](scripts/trends_fetcher.py) | Live Indian trend ingestion (Google News India Hindi RSS + Google Trends India RSS) with offline fallback | `urllib.request`, `xml.etree.ElementTree` |
| [`scripts/caption_generator.py`](scripts/caption_generator.py) | Multi-beat script planner, keyword highlighting, Hindi/English templates, niche hashtag builder, optional Gemini/OpenAI JSON generation | Gemini REST / OpenAI REST / Deterministic |
| [`scripts/tts_engine.py`](scripts/tts_engine.py) | Per-beat voice synthesis (Cartesia Sonic 3.6 + IPv4-pinned Edge-TTS fallback), exact `ffprobe` alignment, FFmpeg ambient synth mixing | Cartesia API, `edge-tts`, `aiohttp`, `ffmpeg` |
| [`scripts/visual_renderer.py`](scripts/visual_renderer.py) & [`scripts/stickman_renderer.py`](scripts/stickman_renderer.py) | Frame-by-frame 9:16 renderer: **2D Stickman Explainer** (expressive character, animated props, yellow marker highlights) + Nebula themes, HarfBuzz Devanagari shaping | `Pillow` (`raqm`), `NumPy`, `libx264` pipe |
| [`scripts/browser_autopost_playbook.md`](scripts/browser_autopost_playbook.md) | Automated Desktop WebView publishing flow for `instagram.com` with strict account verification | `browser_mcp` |
| [`scripts/autopost_playbook.md`](scripts/autopost_playbook.md) | Automated Android Accessibility UI publishing flow for `com.instagram.android` with account switcher guard | `android_automation_mcp` |

---

## Quick Start (Template Setup)

### 1. Prerequisites
- **Python 3.10+**
- **FFmpeg** (`ffmpeg` and `ffprobe` in `PATH` with `libx264` and `aac`)
- **Pillow with HarfBuzz (`raqm`)** for Devanagari/Hindi text shaping

```bash
git clone <your-repo-url>
cd insta-reel-automation
pip install -r requirements.txt
```

### 2. Configure Template Files
```bash
cp config.example.json config.json
cp topics_queue.example.json topics_queue.json
cp .env.example .env
```

Edit `.env` (gitignored):
```dotenv
CARTESIA_API_KEY=sk_car_...   # Optional; falls back to Edge-TTS if empty
GEMINI_API_KEY=               # Optional; enhances scripts via Gemini
OPENAI_API_KEY=               # Optional; enhances scripts via OpenAI
```

Update `config.json` (gitignored):
- Set `"target_username"` under `"instagram"` to your target handle.
- Verify font paths under `"fonts"` exist on your host OS (Linux, macOS, or Termux).

### 3. Launch the Interactive Node-Graph Dashboard (Optional)
```bash
python3 dashboard/server.py
# Open http://127.0.0.1:8787
```

---

## CLI Reference

```bash
# 1. Fetch top 5 live Indian trending topics into topics_queue.json
python3 scripts/reel_pipeline.py --fetch-trends 5

# 2. Fetch #1 Indian trending topic right now and render a Hindi Reel immediately
python3 scripts/reel_pipeline.py --trending-now

# 3. Render the next pending item in topics_queue.json (auto-fetches trends if queue is empty)
python3 scripts/reel_pipeline.py --next

# 4. Render from a custom structured script JSON (e.g., mystery template)
python3 scripts/reel_pipeline.py \
  --script-json scripts/templates/mystery_reel.example.json \
  --language hi \
  --theme crimson

# 5. Render from any topic directly
python3 scripts/reel_pipeline.py \
  --topic "ISRO का नया मिशन" \
  --niche india_trending \
  --language hi \
  --theme cosmic

# 6. Queue & status management
python3 scripts/reel_pipeline.py --add-topic "AI Automation Tips" --niche tech --language en --theme cyber
python3 scripts/reel_pipeline.py --status
python3 scripts/reel_pipeline.py --mark-posted reel_001
```

### Optional Flags
- `--no-sdcard` — Skip copying the final `.mp4` to `sdcard_reels_dir` (recommended on desktop Linux/macOS).
- `--no-clipboard` — Skip calling `termux-clipboard-set`.

---

## Custom Script JSON Schema

See [`scripts/templates/mystery_reel.example.json`](scripts/templates/mystery_reel.example.json) for a full working example:

```json
{
  "hook_title": "SHORT HOOK TITLE",
  "badge": "INDIAN MYSTERY // HINDI",
  "beats": [
    {
      "spoken": "Full spoken sentence synthesized by TTS.",
      "display": "Short on-screen kinetic caption",
      "highlight": "kinetic",
      "scene_label": "01 // HOOK",
      "image_path": "/optional/path/to/background.jpg"
    }
  ],
  "caption": "Instagram caption body with CTA.",
  "hashtags": ["#indianmystery", "#hindireels", "#reelsinstagram"]
}
```

---

## Safety & Security Guardrails
- **Zero Secrets in Git**: `.env`, `config.json`, `topics_queue.json`, and `out/` are excluded via [`.gitignore`](.gitignore).
- **Target Account Lock**: Both publishing playbooks verify `target_username` before opening Create and abort immediately if another account is active.
- **Word-Boundary Devanagari Highlighting**: [`visual_renderer.py`](scripts/visual_renderer.py) only splits caption text on space boundaries so HarfBuzz conjuncts/matras never break mid-glyph.

## License
[MIT](LICENSE)
