"""Run the whole project locally without Azure.

    python backend/dev_server.py      # then open http://localhost:4280

* Serves ../frontend as static files and the API under /api (same handlers as
  the Azure Functions app).
* Uses ./local_data instead of Blob Storage / Cosmos DB.
* Simulates the blob trigger: a watcher thread calls the same pipeline whenever
  local_data/blob/datasets/All_Diets.csv changes. Copy a new version of the CSV
  there to watch it get processed once.
"""
import json
import logging
import os
import shutil
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = Path(os.environ.get("LOCAL_DATA_DIR", HERE / "local_data"))
PORT = int(os.environ.get("PORT", "4280"))


def _bootstrap_env():
    """Create persistent dev secrets on first run (never used in Azure)."""
    DATA.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("LOCAL_DATA_DIR", str(DATA))
    secrets_file = DATA / ".dev_secrets.json"
    if secrets_file.exists():
        secrets = json.loads(secrets_file.read_text())
    else:
        import secrets as s
        from cryptography.fernet import Fernet
        secrets = {"JWT_SECRET": s.token_urlsafe(48), "PII_HMAC_KEY": s.token_urlsafe(48),
                   "FIELD_ENCRYPTION_KEY": Fernet.generate_key().decode()}
        secrets_file.write_text(json.dumps(secrets))
    for k, v in secrets.items():
        os.environ.setdefault(k, v)
    os.environ.setdefault("FRONTEND_URL", f"http://localhost:{PORT}")
    os.environ.setdefault("PUBLIC_API_BASE", f"http://localhost:{PORT}")
    # Optional: load OAuth client ids/secrets from local.settings.json if present.
    settings = HERE / "local.settings.json"
    if settings.exists():
        for k, v in json.loads(settings.read_text()).get("Values", {}).items():
            if k.startswith(("GITHUB_", "GOOGLE_")) and v:
                os.environ.setdefault(k, v)


_bootstrap_env()
sys.path.insert(0, str(HERE))
from core import api, config, pipeline  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")


def watch_dataset(interval=2.0):
    """Local stand-in for the Azure blob trigger."""
    target = DATA / "blob" / config.DATASET_CONTAINER / config.DATASET_BLOB
    if not target.exists():
        sample = ROOT / "data" / "All_Diets.csv"
        if sample.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(sample, target)
    last = None
    while True:
        try:
            if target.exists():
                mtime = target.stat().st_mtime_ns
                if mtime != last:
                    last = mtime
                    time.sleep(0.3)  # let the writer finish
                    logging.info("[blob-trigger] %s changed", target.name)
                    pipeline.process_dataset(target.read_bytes(), source="local-blob-watcher")
        except Exception:  # noqa: BLE001
            logging.exception("Watcher failed")
        time.sleep(interval)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "frontend"), **kwargs)

    def _api(self):
        parts = urlsplit(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        req = api.Request(method=self.command, path=parts.path,
                          query=dict(parse_qsl(parts.query)),
                          headers={k.lower(): v for k, v in self.headers.items()},
                          body=self.rfile.read(length) if length else b"")
        resp = api.dispatch(req)
        body = resp.encoded()
        self.send_response(resp.status)
        for k, v in resp.headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api()
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/"):
            return self._api()
        self.send_error(405)

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):
        logging.getLogger("http").info(fmt, *args)


if __name__ == "__main__":
    threading.Thread(target=watch_dataset, daemon=True).start()
    print(f"Nutritional Insights running at http://localhost:{PORT}  (data dir: {DATA})")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
