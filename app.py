# language: Python 3.10+, file: app.py, target: Render (gunicorn)
# requer: pip install flask yt-dlp gunicorn

import os
import uuid
import threading
import time
from flask import Flask, request, jsonify, send_file, after_this_request
from flask_cors import CORS
import yt_dlp

app = Flask(__name__)
CORS(app)

DOWNLOAD_DIR = "/tmp/kaneki_downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

jobs = {}  # job_id -> { status, progress, file_path, filename, error }


def cleanup_file(path: str, delay: int = 120):
    """Remove o arquivo após delay segundos."""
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

    def hook(d):
        if d["status"] == "downloading":
            pct_str = d.get("_percent_str", "0%").strip().replace("%", "")
            try:
                job["progress"] = float(pct_str)
            except ValueError:
                pass
        elif d["status"] == "finished":
            job["progress"] = 99
            job["file_path"] = d["filename"]

    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": out_tmpl,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "progress_hooks": [hook],
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            # após merge o arquivo final pode ter extensão diferente
            final = ydl.prepare_filename(info)
            if not os.path.exists(final):
                # tenta encontrar o mp4 gerado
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


@app.route("/api/download", methods=["POST"])
def start_download():
    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "url obrigatória"}), 400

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
        return jsonify({"error": "job não encontrado"}), 404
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
        return jsonify({"error": "arquivo não disponível"}), 404

    path = job["file_path"]
    fname = job["filename"] or "video.mp4"

    if not os.path.exists(path):
        return jsonify({"error": "arquivo não encontrado no servidor"}), 404

    cleanup_file(path, delay=120)

    return send_file(path, as_attachment=True, download_name=fname)


@app.route("/health")
def health():
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
