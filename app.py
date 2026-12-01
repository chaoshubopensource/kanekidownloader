# language: Python 3.10+, file: app.py, target: Render (gunicorn)
# requer: pip install flask flask-cors yt-dlp gunicorn

import os
import uuid
import threading
import time
import tempfile
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp

app = Flask(__name__)
CORS(app)

DOWNLOAD_DIR = "/tmp/kaneki_downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

jobs = {}


def get_cookie_file():
    cookies = os.environ.get("YOUTUBE_COOKIES", "").strip()
    if not cookies:
        return None
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, prefix="yt_cookies_"
    )
    tmp.write(cookies)
    tmp.flush()
    tmp.close()
    return tmp.name


def cleanup_file(path: str, delay: int = 120):
    def _rm():
        time.sleep(delay)
        try:
            os.remove(path)
        except Exception:
            pass
    threading.Thread(target=_rm, daemon=True).start()


def run_download(job_id: str, url: str):
    job = jobs[job_id]
    out_tmpl = os.path.join(DOWNLOAD_DIR, f"{job_id}_%(title)s.%(ext)s")
    cookie_file = get_cookie_file()

    def hook(d):
        if d["status"] == "downloading":
            pct_str = d.get("_percent_str", "0%").strip().replace("%", "")
            try:
                job["progress"] = float(pct_str)
            except ValueError:
                pass
        elif d["status"] == "finished":
            job["progress"] = 99

    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": out_tmpl,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "progress_hooks": [hook],
        # bypass bot-check em datacenter
        "extractor_args": {
            "youtube": {
                "player_client": ["web_creator", "ios"],
            }
        },
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        },
    }

    if cookie_file:
        ydl_opts["cookiefile"] = cookie_file

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            final = ydl.prepare_filename(info)
            if not os.path.exists(final):
                base = os.path.splitext(final)[0]
                for ext in [".mp4", ".mkv", ".webm"]:
                    candidate = base + ext
                    if os.path.exists(candidate):
                        final = candidate
                        break
            job["file_path"] = final
            job["filename"] = info.get("title", "video") + ".mp4"
            job["progress"] = 100
            job["status"] = "done"
    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)
    finally:
        if cookie_file:
            try:
                os.remove(cookie_file)
            except Exception:
                pass


@app.route("/api/download", methods=["POST"])
def start_download():
    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "url obrigatoria"}), 400

    job_id = str(uuid.uuid4())
    jobs[job_id] = {
        "status": "downloading",
        "progress": 0,
        "file_path": None,
        "filename": None,
        "error": None,
    }

    threading.Thread(target=run_download, args=(job_id, url), daemon=True).start()
    return jsonify({"job_id": job_id}), 202


@app.route("/api/status/<job_id>")
def job_status(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "job nao encontrado"}), 404
    return jsonify({
        "status": job["status"],
        "progress": job["progress"],
        "filename": job["filename"],
        "error": job["error"],
    })


@app.route("/api/file/<job_id>")
def serve_file(job_id):
    job = jobs.get(job_id)
    if not job or job["status"] != "done":
        return jsonify({"error": "arquivo nao disponivel"}), 404

    path = job["file_path"]
    fname = job["filename"] or "video.mp4"

    if not os.path.exists(path):
        return jsonify({"error": "arquivo nao encontrado no servidor"}), 404

    cleanup_file(path, delay=120)
    return send_file(path, as_attachment=True, download_name=fname)


@app.route("/health")
def health():
    has_cookies = bool(os.environ.get("YOUTUBE_COOKIES", "").strip())
    return jsonify({"ok": True, "cookies": has_cookies})


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
