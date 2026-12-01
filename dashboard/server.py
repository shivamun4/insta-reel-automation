#!/usr/bin/env python3
"""Lightweight local HTTP server for the Instagram Reel Automation Node-Graph Dashboard."""

import argparse
import datetime
import glob
import http.server
import json
import os
import subprocess
import threading

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DASHBOARD_DIR = os.path.dirname(os.path.abspath(__file__))
PIPELINE_PY = os.path.join(BASE_DIR, "scripts", "reel_pipeline.py")

_RUN_LOCK = threading.Lock()
_LAST_LOG_LINES: list[str] = [
    "[init] Dashboard server ready — reading live queue & render manifests",
]


def _load_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _load_config() -> dict:
    cfg_path = os.path.join(BASE_DIR, "config.json")
    if not os.path.exists(cfg_path):
        cfg_path = os.path.join(BASE_DIR, "config.example.json")
    return _load_json(cfg_path, {}) or {}


def _has_cartesia_key() -> bool:
    if os.environ.get("CARTESIA_API_KEY", "").strip():
        return True
    env_path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("CARTESIA_API_KEY=") and len(line.split("=", 1)[1].strip()) > 5:
                    return True
    return False


def build_state() -> dict:
    cfg = _load_config()
    qpath = cfg.get("paths", {}).get("queue_file", "topics_queue.json")
    if not os.path.isabs(qpath):
        qpath = os.path.join(BASE_DIR, qpath)
    if not os.path.exists(qpath):
        qpath = os.path.join(BASE_DIR, "topics_queue.example.json")

    queue = _load_json(qpath, []) or []
    out_dir = cfg.get("paths", {}).get("local_out_dir", "out")
    if not os.path.isabs(out_dir):
        out_dir = os.path.join(BASE_DIR, out_dir)

    manifests = []
    for mpath in sorted(glob.glob(os.path.join(out_dir, "*", "reel_manifest.json"))):
        m = _load_json(mpath)
        if m:
            manifests.append(m)

    latest = manifests[-1] if manifests else None
    pending_count = sum(1 for x in queue if x.get("status") == "pending")
    rendered_count = sum(1 for x in queue if x.get("status") == "rendered")
    posted_count = sum(1 for x in queue if x.get("status") == "posted")

    target_user = cfg.get("instagram", {}).get("target_username", "your_handle")
    voice_name = cfg.get("tts", {}).get("cartesia", {}).get("voice", "rohan")
    model_name = cfg.get("tts", {}).get("cartesia", {}).get("model", "sonic-3.6")
    lang = cfg.get("tts", {}).get("default_language", "hi")

    logs = list(_LAST_LOG_LINES)
    if latest:
        logs.append(
            f"[render] {os.path.basename(latest.get('local_mp4', 'reel.mp4'))} "
            f"({latest.get('duration_sec', 0)}s) — voice: {latest.get('voice', 'tts')}"
        )
        if latest.get("sdcard_mp4"):
            logs.append(f"[export] synced -> {latest['sdcard_mp4']}")
        logs.append(f"[caption] {len(latest.get('beats', []))} kinetic beats + hashtags ready for @{target_user}")

    return {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "target_username": target_user,
        "language": lang,
        "cartesia_ready": _has_cartesia_key(),
        "voice_label": f"Cartesia {voice_name.title()} ({model_name})" if _has_cartesia_key() else "Edge-TTS Fallback",
        "queue": {
            "total": len(queue),
            "pending": pending_count,
            "rendered": rendered_count,
            "posted": posted_count,
            "items": queue[-8:],
        },
        "renders_count": len(manifests),
        "latest_manifest": latest,
        "logs": logs[-8:],
    }


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/api/state":
            return self._send_json(200, build_state())

        if self.path in ("/", "/index.html"):
            index_path = os.path.join(DASHBOARD_DIR, "index.html")
            with open(index_path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_error(404, "Not found")

    def do_POST(self):
        if self.path == "/api/fetch-trends":
            if not _RUN_LOCK.acquire(blocking=False):
                return self._send_json(409, {"status": "busy", "message": "Pipeline already running"})
            try:
                res = subprocess.run(
                    ["python3", PIPELINE_PY, "--fetch-trends", "3"],
                    capture_output=True,
                    text=True,
                    timeout=25,
                )
                _LAST_LOG_LINES.append(f"[trends] fetch exit={res.returncode}")
                return self._send_json(200, {"status": "ok", "state": build_state()})
            finally:
                _RUN_LOCK.release()

        self.send_error(404, "Not found")

    def log_message(self, format, *args):
        return


def main():
    parser = argparse.ArgumentParser(description="Serve the Node-Graph Automation Dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    srv = http.server.ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"Insta-Reel Node-Graph Dashboard -> http://{args.host}:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
