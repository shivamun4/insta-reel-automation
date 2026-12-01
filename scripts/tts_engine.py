"""Voiceover synthesis (Cartesia Sonic Rohan + Edge-TTS fallback) and FFmpeg audio mixer."""

import asyncio
import json
import os
import socket
import subprocess
import urllib.request
import aiohttp
import edge_tts

# Force IPv4 for Bing Edge-TTS WebSocket connections (avoids IPv6 ConnectionResetError on Android/Termux)
_orig_tcp_connector_init = aiohttp.TCPConnector.__init__


def _ipv4_tcp_connector_init(self, *args, **kwargs):
    kwargs.setdefault("family", socket.AF_INET)
    return _orig_tcp_connector_init(self, *args, **kwargs)


aiohttp.TCPConnector.__init__ = _ipv4_tcp_connector_init

CARTESIA_VOICES = {
    "rohan": "4877b818-c7fe-4c89-b1cf-eadf8e23da72",
    "dev": "910fb75e-1d20-4840-ac63-ac6b26a71bdc",
    "neha": "47f3bbb1-e98f-4e0c-92c5-5f0325e1e206",
    "anuj": "7e8cb11d-37af-476b-ab8f-25da99b18644",
}

CARTESIA_EMOTION_MAP = {
    "neutral": [],
    "calm": ["curiosity:low", "positivity:low"],
    "content": ["positivity:high"],
    "excited": ["surprise:high", "positivity:high"],
    "dramatic": ["surprise:high"],
    "urgent": ["anger:medium", "surprise:medium"],
}


def load_dotenv_key(env_name: str, project_root: str) -> str:
    val = os.environ.get(env_name, "").strip()
    if val:
        return val
    env_path = os.path.join(project_root, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == env_name:
                    return v.strip().strip('"').strip("'")
    return ""


def ffprobe_duration(media_path: str) -> float:
    """Return exact duration in seconds of an audio/video file via ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        media_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    return float(data["format"]["duration"])


def _synthesize_cartesia_beat(
    text: str,
    api_key: str,
    voice_id: str,
    model: str,
    language: str,
    emotion: str,
    out_raw_wav: str,
) -> None:
    voice_dict: dict = {"mode": "id", "id": voice_id}
    tags = CARTESIA_EMOTION_MAP.get(emotion.lower(), [])
    if tags:
        voice_dict["__experimental_controls"] = {"emotion": tags}

    payload = {
        "model_id": model,
        "transcript": text.strip(),
        "voice": voice_dict,
        "output_format": {
            "container": "wav",
            "encoding": "pcm_s16le",
            "sample_rate": 44100,
        },
        "language": "hi" if language.startswith("hi") else "en",
    }
    req = urllib.request.Request(
        "https://api.cartesia.ai/tts/bytes",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "X-API-Key": api_key,
            "Cartesia-Version": "2024-06-10",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        audio_bytes = resp.read()
    with open(out_raw_wav, "wb") as f:
        f.write(audio_bytes)


async def _synthesize_edge_beat(text: str, voice: str, rate: str, out_mp3: str) -> None:
    last_err = None
    for attempt in range(3):
        try:
            communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            await communicate.save(out_mp3)
            return
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(0.8 * (attempt + 1))
    raise last_err


def _generate_silence_wav(duration_sec: float, out_wav: str) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            f"{duration_sec:.3f}",
            "-c:a",
            "pcm_s16le",
            out_wav,
        ],
        capture_output=True,
        check=True,
    )


def _generate_ambient_bed(duration_sec: float, out_wav: str) -> None:
    """Synthesize a clean atmospheric synth drone bed using FFmpeg filters."""
    fade_out_start = max(0.5, duration_sec - 1.5)
    filter_expr = (
        f"sine=f=110:r=44100:d={duration_sec:.3f}[s1];"
        f"sine=f=164.81:r=44100:d={duration_sec:.3f}[s2];"
        f"sine=f=220:r=44100:d={duration_sec:.3f}[s3];"
        f"anoisesrc=color=pink:r=44100:d={duration_sec:.3f},lowpass=f=420,volume=0.25[n1];"
        "[s1][s2][s3][n1]amix=inputs=4:weights=0.45 0.30 0.20 0.25:normalize=0,"
        "lowpass=f=900,aecho=0.8:0.7:60:0.3,"
        f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_start:.3f}:d=1.4,"
        "pan=stereo|c0=c0|c1=c0"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-filter_complex",
            filter_expr,
            "-t",
            f"{duration_sec:.3f}",
            "-c:a",
            "pcm_s16le",
            out_wav,
        ],
        capture_output=True,
        check=True,
    )


def build_voiceover_and_timings(
    beats: list[dict],
    work_dir: str,
    voice: str,
    rate: str = "+4%",
    pause_sec: float = 0.22,
    ambient_volume: float = 0.09,
    tts_config: dict | None = None,
    language: str = "hi",
    project_root: str = "",
) -> tuple[str, list[dict], float, str]:
    """Synthesize each beat (Cartesia Rohan preferred when key set, else Edge-TTS).

    Returns (master_audio_wav, timed_beats, total_duration_sec, voice_used).
    """
    os.makedirs(work_dir, exist_ok=True)
    audio_dir = os.path.join(work_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)

    tcfg = tts_config or {}
    provider = tcfg.get("provider", "edge").lower()
    cart_cfg = tcfg.get("cartesia", {})
    api_key = load_dotenv_key(cart_cfg.get("api_key_env", "CARTESIA_API_KEY"), project_root)

    raw_files: list[str] = []
    voice_used = f"edge-tts:{voice}"

    if provider == "cartesia" and api_key:
        c_voice = cart_cfg.get("voice", "rohan")
        c_voice_id = cart_cfg.get("voice_id") or CARTESIA_VOICES.get(c_voice.lower(), CARTESIA_VOICES["rohan"])
        c_model = cart_cfg.get("model", "sonic-3.6")
        c_emotion = cart_cfg.get("emotion", "content")
        try:
            for idx, beat in enumerate(beats):
                raw_wav = os.path.join(audio_dir, f"beat_{idx:02d}_raw.wav")
                spoken = beat.get("spoken") or beat.get("text") or ""
                _synthesize_cartesia_beat(
                    text=spoken,
                    api_key=api_key,
                    voice_id=c_voice_id,
                    model=c_model,
                    language=language,
                    emotion=c_emotion,
                    out_raw_wav=raw_wav,
                )
                raw_files.append(raw_wav)
            voice_used = f"cartesia:{c_voice} ({c_model})"
        except Exception as exc:
            if not cart_cfg.get("fallback_to_edge_tts", True):
                raise
            print(f"[tts_engine] Cartesia error ({exc}); falling back to Edge-TTS.", flush=True)
            raw_files.clear()

    if not raw_files:
        async def _run_edge():
            for idx, beat in enumerate(beats):
                mp3_path = os.path.join(audio_dir, f"beat_{idx:02d}_raw.mp3")
                spoken = beat.get("spoken") or beat.get("text") or ""
                await _synthesize_edge_beat(spoken, voice, rate, mp3_path)
                raw_files.append(mp3_path)
                if idx < len(beats) - 1:
                    await asyncio.sleep(0.25)

        asyncio.run(_run_edge())
        voice_used = f"edge-tts:{voice}"

    pause_wav = os.path.join(audio_dir, "pause.wav")
    _generate_silence_wav(pause_sec, pause_wav)
    lead_in_sec = 0.20
    lead_wav = os.path.join(audio_dir, "lead_in.wav")
    _generate_silence_wav(lead_in_sec, lead_wav)

    concat_files = [lead_wav]
    cursor = lead_in_sec
    timed_beats = []

    for idx, (beat, raw_path) in enumerate(zip(beats, raw_files)):
        wav_path = os.path.join(audio_dir, f"beat_{idx:02d}.wav")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                raw_path,
                "-ar",
                "44100",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                wav_path,
            ],
            capture_output=True,
            check=True,
        )
        dur = ffprobe_duration(wav_path)
        t0 = cursor
        t1 = cursor + dur + (pause_sec if idx < len(beats) - 1 else 0.45)

        updated = dict(beat)
        updated["t0"] = round(t0, 3)
        updated["t1"] = round(t1, 3)
        timed_beats.append(updated)

        concat_files.append(wav_path)
        if idx < len(beats) - 1:
            concat_files.append(pause_wav)
        cursor = t1

    tail_wav = os.path.join(audio_dir, "tail_out.wav")
    _generate_silence_wav(0.45, tail_wav)
    concat_files.append(tail_wav)

    concat_list = os.path.join(audio_dir, "concat.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for path in concat_files:
            f.write(f"file '{path}'\n")

    vo_wav = os.path.join(audio_dir, "vo_master.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_list,
            "-c:a",
            "pcm_s16le",
            vo_wav,
        ],
        capture_output=True,
        check=True,
    )

    total_duration = ffprobe_duration(vo_wav)
    master_wav = os.path.join(audio_dir, "master_audio.wav")

    if ambient_volume > 0:
        ambient_wav = os.path.join(audio_dir, "ambient_bed.wav")
        _generate_ambient_bed(total_duration, ambient_wav)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                vo_wav,
                "-i",
                ambient_wav,
                "-filter_complex",
                (
                    f"[0:a]dynaudnorm=f=150:g=11[vo];"
                    f"[1:a]volume={ambient_volume:.3f}[bg];"
                    "[vo][bg]amix=inputs=2:duration=first:normalize=0,"
                    "alimiter=limit=0.95"
                ),
                "-c:a",
                "pcm_s16le",
                master_wav,
            ],
            capture_output=True,
            check=True,
        )
    else:
        master_wav = vo_wav

    return master_wav, timed_beats, total_duration, voice_used
