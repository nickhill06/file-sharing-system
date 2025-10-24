import os
import random
import string
import time
import threading
from flask import Flask, request, send_file, render_template
from werkzeug.utils import secure_filename
from threading import Lock

app = Flask(__name__)

# --- Config ---
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024  # 25 MB
LINK_EXPIRY = 15 * 60  # 15 minutes in seconds

# Store mapping: { random_id: {"path":..., "time":...} }
file_links = {}
file_links_lock = Lock()  # Thread synchronization lock

def generate_random_string(length=8):
    """Generate random ID for each file link"""
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

@app.errorhandler(413)
def file_too_large(e):
    return "File is too large. Max limit is 25 MB.", 413

@app.route("/", methods=["GET", "POST"])
def upload():
    if request.method == "POST":
        if 'file' not in request.files:
            return render_template("index.html", link=None, error="No file selected")

        file = request.files['file']
        if file.filename == "":
            return render_template("index.html", link=None, error="No file selected")

        # Sanitize filename
        original_filename = secure_filename(file.filename)
        # Generate unique ID for filename and link
        random_id = generate_random_string()
        filename = f"{random_id}_{original_filename}"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)

        with file_links_lock:
            file_links[random_id] = {"path": filepath, "time": time.time()}

        share_link = request.host_url + random_id
        return render_template("index.html", link=share_link, error=None)

    return render_template("index.html", link=None, error=None)

@app.route("/<random_id>")
def download(random_id):
    with file_links_lock:
        file_info = file_links.get(random_id)
        if not file_info:
            return "Invalid or expired link", 404
        if time.time() - file_info["time"] > LINK_EXPIRY:
            try:
                os.remove(file_info["path"])
            except FileNotFoundError:
                pass
            del file_links[random_id]
            return "Invalid or expired link", 404

    return send_file(file_info["path"], as_attachment=True)

def cleanup_expired_files():
    while True:
        now = time.time()
        expired_keys = []
        with file_links_lock:
            for key, info in list(file_links.items()):
                if now - info["time"] > LINK_EXPIRY:
                    try:
                        os.remove(info["path"])
                    except FileNotFoundError:
                        pass
                    expired_keys.append(key)
            for key in expired_keys:
                del file_links[key]
        time.sleep(60)  # Run cleanup every 60 seconds

threading.Thread(target=cleanup_expired_files, daemon=True).start()

if __name__ == "__main__":
    app.run(debug=True)
