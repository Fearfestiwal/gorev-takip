import http.server
import ipaddress
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import urllib.parse
from datetime import datetime

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

PORT = 8080
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "veriler.json")
MAX_BODY_BYTES = 10 * 1024 * 1024  # 10 MB

DATA_LOCK = threading.Lock()

ALLOWED_STATIC_EXTENSIONS = {".html", ".js", ".css", ".svg", ".png", ".ico"}
ALLOWED_EXACT_PATHS = {"/manifest.json"}

LIST_KEYS = ("tasks", "team", "branches", "departments", "deletedIds", "deletedMemberNames")
STR_KEYS = ("notes", "adminPassword")

DEFAULT_TEAM = []
DEFAULT_TASKS = []
DEFAULT_BRANCHES = [
    "Bornova - Özkanlar",
    "Göztepe - Güzelyalı",
    "Konak - Çankaya",
    "Karşıyaka - Aksoy",
    "Aliağa",
    "Hatay Şube",
    "Hatay - Nokta (Hatay 2)",
    "Çankaya - Borsa",
    "Merkez / Genel"
]
DEFAULT_DEPARTMENTS = [
    "Üretim",
    "Lojistik",
    "Muhasebe",
    "Satınalma",
    "İnsan Kaynakları (İK)",
    "Ballıdede",
    "Genel Müdürlük",
    "Şube Operasyon"
]


class DataReadError(Exception):
    """Raised when an existing veriler.json cannot be read or parsed."""


def _default_data():
    return {
        "team": list(DEFAULT_TEAM),
        "tasks": list(DEFAULT_TASKS),
        "notes": "",
        "adminPassword": "1978",
        "branches": list(DEFAULT_BRANCHES),
        "departments": list(DEFAULT_DEPARTMENTS),
        "deletedIds": [],
        "deletedMemberNames": []
    }


def _backup_corrupt_data_file():
    if not os.path.exists(DATA_FILE):
        return None
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{DATA_FILE}.{stamp}.corrupt.bak"
    try:
        shutil.copy2(DATA_FILE, backup_path)
        return backup_path
    except Exception as exc:
        print(f"[HATA] Bozuk veriler.json yedeklenemedi: {exc}", file=sys.stderr)
        return None


def load_data():
    defaults = _default_data()
    if not os.path.exists(DATA_FILE):
        return defaults
    try:
        with open(DATA_FILE, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("veriler.json kök nesnesi bir JSON objesi olmalıdır")
        merged = dict(defaults)
        merged.update(data)
        return merged
    except Exception as exc:
        backup_path = _backup_corrupt_data_file()
        print(
            f"[HATA] veriler.json okunamadı veya bozuk ({exc}). Yedek: {backup_path}",
            file=sys.stderr,
        )
        raise DataReadError(f"Veritabanı dosyası okunamadı veya bozuk: {exc}") from exc


def save_data(data):
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=BASE_DIR,
            prefix="veriler.",
            suffix=".tmp",
            delete=False,
        ) as f:
            tmp_path = f.name
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, DATA_FILE)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def is_allowed_origin(origin):
    if not origin:
        return False
    try:
        parsed = urllib.parse.urlparse(origin)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        local_host = socket.gethostname().lower()
        if host == local_host or host.endswith(".local"):
            return True
    except Exception:
        pass
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return False


def is_allowed_static_path(raw_path):
    clean_path = urllib.parse.unquote(urllib.parse.urlsplit(raw_path).path)
    clean_path = clean_path.replace("\\", "/")
    if not clean_path.startswith("/"):
        return False

    segments = [seg for seg in clean_path.split("/") if seg]
    if not segments:
        return True  # root -> index.html

    for seg in segments:
        if seg in (".", "..") or seg.startswith("."):
            return False

    lower_path = "/" + "/".join(segments).lower()
    if lower_path in ALLOWED_EXACT_PATHS:
        allowed = True
    else:
        _, ext = os.path.splitext(lower_path)
        allowed = ext in ALLOWED_STATIC_EXTENSIONS

    if not allowed:
        return False

    resolved = os.path.realpath(os.path.join(BASE_DIR, *segments))
    base_real = os.path.realpath(BASE_DIR)
    try:
        return os.path.commonpath([resolved, base_real]) == base_real
    except ValueError:
        return False


class TaskServerHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def _send_json(self, status_code, obj):
        payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def end_headers(self):
        origin = self.headers.get("Origin")
        if origin and is_allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        super().end_headers()

    def do_OPTIONS(self):
        origin = self.headers.get("Origin")
        if origin and not is_allowed_origin(origin):
            self.send_error(403, "Origin Not Allowed")
            return
        self.send_response(204)
        self.end_headers()

    def do_HEAD(self):
        clean_path = urllib.parse.urlsplit(self.path).path
        if clean_path in ("/", ""):
            self.path = "/index.html"
            super().do_HEAD()
            return
        if clean_path == "/api/data":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            return
        if not is_allowed_static_path(self.path):
            self.send_error(403, "Forbidden")
            return
        super().do_HEAD()

    def do_GET(self):
        clean_path = urllib.parse.urlsplit(self.path).path

        # Serve index.html directly with HTTP 200 on root (avoids 302 SW cache issues)
        if clean_path in ("/", ""):
            self.path = "/index.html"
            super().do_GET()
            return

        if clean_path == "/api/data":
            try:
                with DATA_LOCK:
                    data = load_data()
                self._send_json(200, data)
            except DataReadError as e:
                self._send_json(500, {"status": "error", "message": str(e)})
            return

        if not is_allowed_static_path(self.path):
            self.send_error(403, "Forbidden")
            return

        super().do_GET()

    def do_POST(self):
        clean_path = urllib.parse.urlsplit(self.path).path
        if clean_path != "/api/data":
            self.send_error(405, "Method Not Allowed")
            return

        try:
            raw_length = self.headers.get("Content-Length", "0")
            try:
                content_length = int(raw_length)
            except (TypeError, ValueError):
                self._send_json(400, {"status": "error", "message": "Geçersiz Content-Length başlığı"})
                return

            if content_length < 0:
                self._send_json(400, {"status": "error", "message": "Content-Length negatif olamaz"})
                return

            if content_length > MAX_BODY_BYTES:
                self._send_json(413, {"status": "error", "message": "İstek gövdesi izin verilen sınırı aşıyor"})
                return

            body = self.rfile.read(content_length)
            posted_data = json.loads(body.decode("utf-8"))
            if not isinstance(posted_data, dict):
                self._send_json(400, {"status": "error", "message": "JSON gövdesi bir nesne olmalıdır"})
                return

            payload_data = posted_data["data"] if "data" in posted_data else posted_data
            if not isinstance(payload_data, dict):
                self._send_json(400, {"status": "error", "message": "Veri alanı bir nesne olmalıdır"})
                return

            validated_updates = {}
            for key in LIST_KEYS:
                if key in payload_data and payload_data[key] is not None:
                    if not isinstance(payload_data[key], list):
                        self._send_json(400, {"status": "error", "message": f"'{key}' alanı liste olmalıdır"})
                        return
                    validated_updates[key] = payload_data[key]

            for key in STR_KEYS:
                if key in payload_data and payload_data[key] is not None:
                    if not isinstance(payload_data[key], str):
                        self._send_json(400, {"status": "error", "message": f"'{key}' alanı metin olmalıdır"})
                        return
                    validated_updates[key] = payload_data[key]

            with DATA_LOCK:
                current_data = load_data()
                current_data.update(validated_updates)
                save_data(current_data)

            self._send_json(200, {"status": "ok", "message": "Kaydedildi"})
        except DataReadError as e:
            self._send_json(500, {"status": "error", "message": str(e)})
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            self._send_json(400, {"status": "error", "message": f"Geçersiz JSON: {e}"})
        except Exception as e:
            self._send_json(500, {"status": "error", "message": f"Sunucu hatası: {e}"})


def get_local_ips():
    ips = []
    try:
        host_name = socket.gethostname()
        for ip in socket.gethostbyname_ex(host_name)[2]:
            if not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass
    return ips


if __name__ == "__main__":
    with DATA_LOCK:
        if not os.path.exists(DATA_FILE):
            save_data(_default_data())

    server_address = ("", PORT)

    with http.server.ThreadingHTTPServer(server_address, TaskServerHandler) as httpd:
        local_ips = get_local_ips()

        print("=" * 70)
        print("  CAN CEREZ (1978 | Adiyla Tadiyla Can'dan) - SIRKET ICI YEREL SUNUCU")
        print("=" * 70)
        print()
        print("  [YONETICI PANELINIZ]:")
        print(f"     -> http://localhost:{PORT}/yonetici.html")
        print()
        print("  [PERSONEL EKRANI] (Diger Bilgisayarlar ve Telefonlar Icin):")
        for ip in local_ips:
            print(f"     -> http://{ip}:{PORT}/personel.html")
        print()
        print(f"  [YEREL VERITABANI]: {os.path.abspath(DATA_FILE)}")
        print("  [GUVENLIK]: Veriler %100 bu bilgisayarda saklanir, disa aktarilmaz.")
        print("=" * 70)
        print("  Sunucuyu durdurmak icin pencereyi kapatabilir veya Ctrl+C yapabilirsiniz.")
        print()

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nSunucu kapatıldı.")
