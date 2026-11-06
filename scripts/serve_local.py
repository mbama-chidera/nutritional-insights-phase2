"""Development preview, explicitly labeled LOCAL. Not Azure deployment evidence."""
import json
import sys
import time
from pathlib import Path
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from analysis import clean_dataset, summarize


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "frontend"), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/config.js":
            body = b'window.APP_CONFIG = { apiBaseUrl: "" };\n'
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path != "/api/insights":
            return super().do_GET()
        started = time.perf_counter()
        try:
            params = {key: values[0] for key, values in parse_qs(parsed.query).items()}
            raw = (ROOT / "phase1/All_Diets.csv").read_bytes()
            rows, imputed = clean_dataset(raw)
            result = summarize(rows, imputed, params.get("diet", "all"), params.get("search", ""), int(params.get("page", 1)), int(params.get("page_size", 10)))
            result["metadata"] = {"source": "Local development dataset", "blob": "All_Diets.csv", "execution_ms": round((time.perf_counter()-started)*1000,2), "generated_at": datetime.now(timezone.utc).isoformat(), "download_bytes":len(raw)}
            self.send_response(200)
        except ValueError as exc:
            result={"error":str(exc)};self.send_response(400)
        body=json.dumps(result,allow_nan=False).encode()
        self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(body)


if __name__ == "__main__":
    print("Local preview: http://127.0.0.1:8080 — not a cloud deployment")
    ThreadingHTTPServer(("127.0.0.1",8080),Handler).serve_forever()
