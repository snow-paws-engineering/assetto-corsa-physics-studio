"""Physics Studio local read-only UI. Python standard library only."""
from __future__ import annotations

import argparse
import json
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from physics import catalog, inspect_car, integer
from models import tyre_preview
from drafts import create_preview, save_copy
from suspension import analyze_car_suspension
from powertrain import analyze_powertrain
from cloner import clone_vehicle
from editor import get_editable_parameters, get_editable_luts, preview_parameter_changes, commit_parameter_changes

BASE = Path(__file__).resolve().parent
MAX_REQUEST = 1024 * 1024


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address):
        super().__init__(address, Handler)
        self.token = secrets.token_urlsafe(32)
        self.cars = {}
        self.root = None
        self.lock = threading.Lock()
        self.previews = {}
        self.editor_previews = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, data, content_type="application/json; charset=utf-8"):
        if isinstance(data, (dict, list)):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        elif isinstance(data, str):
            data = data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def local_request(self):
        expected = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == expected and self.headers.get("Origin", f"http://{expected}") == f"http://{expected}"

    def do_GET(self):
        if not self.local_request():
            return self.send(403, {"error": "この接続元からは利用できません"})
        path = urlsplit(self.path).path
        if path == "/api/session":
            return self.send(200, {"token": self.server.token, "version": "0.3.0"})
        static = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/charts.js": ("charts.js", "text/javascript; charset=utf-8"),
                  "/kinematics_sim.js": ("kinematics_sim.js", "text/javascript; charset=utf-8"),
                  "/analysis.js": ("analysis.js", "text/javascript; charset=utf-8"),
                  "/tuning.js": ("tuning.js", "text/javascript; charset=utf-8"),
                  "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path not in static:
            return self.send(404, {"error": "見つかりません"})
        filename, kind = static[path]
        self.send(200, (BASE / "web" / filename).read_bytes(), kind)

    def do_POST(self):
        if not self.local_request() or not secrets.compare_digest(self.headers.get("X-Studio-Token", ""), self.server.token):
            # Drain small rejected requests before closing: unread POST bytes can cause a Windows TCP reset.
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if 0 < size <= 16000:
                    self.connection.settimeout(2)
                    self.rfile.read(size)
            except (OSError, ValueError):
                pass
            return self.send(403, {"error": "この接続元からは操作できません"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > MAX_REQUEST:
                return self.send(413, {"error": "要求が大きすぎます"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("要求の形式が不正です")
            path = urlsplit(self.path).path
            if path == "/api/browse":
                import tkinter as tk
                from tkinter import filedialog
                window = tk.Tk()
                window.withdraw()
                window.attributes("-topmost", True)
                try:
                    selected = filedialog.askdirectory(parent=window, title="Assetto Corsa または車両フォルダーを選択")
                finally:
                    window.destroy()
                return self.send(200, {"path": selected})
            if path in ("/api/open", "/api/demo"):
                folder = str(BASE / "demo") if path == "/api/demo" else body.get("path", "")
                if not isinstance(folder, str) or not folder.strip():
                    raise ValueError("フォルダーを選択または入力してください")
                root, cars = catalog(folder)
                with self.server.lock:
                    self.server.root = root
                    self.server.cars = {car["id"]: car for car in cars}
                return self.send(200, {"root": str(root), "cars": cars, "demo": path == "/api/demo"})
            if path == "/api/draft-save":
                preview_id = body.get('preview_id')
                if not isinstance(preview_id, str):
                    raise ValueError('変更プレビューを作成してください')
                with self.server.lock:
                    preview = self.server.previews.pop(preview_id, None)
                if preview is None:
                    raise ValueError('プレビューが失効しました。作成し直してください')
                return self.send(200, save_copy(preview, BASE / 'projects'))
            if path == "/api/clone-car":
                car_id = body.get("id")
                new_id = body.get("new_id", "")
                new_name = body.get("new_name", "")
                with self.server.lock:
                    car = self.server.cars.get(car_id)
                if car is None:
                    return self.send(404, {"error": "元車両が見つかりません"})
                result = clone_vehicle(car, new_id, new_name)
                # Refresh car list
                if self.server.root:
                    _, cars = catalog(str(self.server.root))
                    with self.server.lock:
                        self.server.cars = {c["id"]: c for c in cars}
                return self.send(200, result)
            if path in ("/api/inspect", "/api/tyre-preview", "/api/draft-preview", "/api/suspension-kinematics", "/api/powertrain", "/api/editable-parameters", "/api/editable-luts", "/api/preview-parameters", "/api/commit-parameters"):
                car_id = body.get("id")
                if not isinstance(car_id, str):
                    raise ValueError("車両IDが不正です")
                with self.server.lock:
                    car = self.server.cars.get(car_id)
                    car = dict(car) if car else None
                if car is None:
                    return self.send(404, {"error": "車両を選び直してください"})
                raw_id = body.get("csp_id")
                csp_id = None if raw_id in (None, "") else integer(str(raw_id))
                if raw_id not in (None, "") and csp_id is None:
                    raise ValueError("CSP IDは数値で入力してください")
                report = inspect_car(car, csp_id)
                if path == '/api/suspension-kinematics':
                    stroke_min = float(body.get('stroke_min', -50.0))
                    stroke_max = float(body.get('stroke_max', 50.0))
                    return self.send(200, analyze_car_suspension(report, stroke_min, stroke_max))
                if path == '/api/powertrain':
                    return self.send(200, analyze_powertrain(report))
                if path == '/api/editable-parameters':
                    return self.send(200, get_editable_parameters(report))
                if path == '/api/editable-luts':
                    return self.send(200, get_editable_luts(report, car))
                if path == '/api/preview-parameters':
                    parameters = body.get('parameters', {})
                    if not isinstance(parameters, dict):
                        raise ValueError("編集パラメータの形式が不正です")
                    expected = body.get('expected_hashes')
                    if expected is not None and expected != {f['file']: f['sha256'] for f in report['files']}:
                        raise ValueError('画面を開いた後に元データが変わりました。再読込してください')
                    preview = preview_parameter_changes(car, report, parameters, body.get('luts'))
                    preview_id = secrets.token_urlsafe(24)
                    with self.server.lock:
                        while len(self.server.editor_previews) >= 3:
                            self.server.editor_previews.pop(next(iter(self.server.editor_previews)))
                        self.server.editor_previews[preview_id] = preview
                    return self.send(200, {"preview_id": preview_id, "patches": preview["patches"]})
                if path == '/api/commit-parameters':
                    preview_id = body.get('preview_id')
                    if not isinstance(preview_id, str):
                        raise ValueError("変更プレビュー情報がありません")
                    with self.server.lock:
                        preview = self.server.editor_previews.pop(preview_id, None)
                    if preview is None:
                        raise ValueError("プレビューが失効しました。差分を作り直してください")
                    if Path(preview["car_path"]).resolve() != Path(car["path"]).resolve():
                        raise ValueError("プレビューを作成した車両と選択中の車両が異なります")
                    with self.server.lock:
                        result = commit_parameter_changes(preview, BASE / 'backups')
                    return self.send(200, result)
                if path == '/api/tyre-preview':
                    return self.send(200, tyre_preview(report, body.get('compound_id'), body.get('load'), body.get('peak_ratio')))
                if path == '/api/draft-preview':
                    options = body.get('options', {})
                    if not isinstance(options, dict):
                        raise ValueError('設定値が不正です')
                    preview = create_preview(car, report, options, body.get('expected_hashes'))
                    preview_id = secrets.token_urlsafe(24)
                    with self.server.lock:
                        while len(self.server.previews) >= 3:
                            self.server.previews.pop(next(iter(self.server.previews)))
                        self.server.previews[preview_id] = preview
                    return self.send(200, {'preview_id': preview_id, 'patches': preview['patches'], 'warnings': preview['warnings']})
                return self.send(200, report)
            return self.send(404, {"error": "見つかりません"})
        except (OSError, ValueError, TypeError) as exc:
            self.send(400, {"error": str(exc)[:300]})
        except Exception:
            self.send(500, {"error": "処理を完了できませんでした。フォルダーとファイルを確認してください"})


def main():
    parser = argparse.ArgumentParser(description="Assetto Corsa Physics Studio")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server = StudioServer(("127.0.0.1", args.port))
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Physics Studio 0.3.0\n{url}\n終了: Ctrl+C", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
