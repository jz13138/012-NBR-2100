#!/usr/bin/env python3
"""LoRaWAN portal: status dashboard, device dataset and telemetry ingest.

Serves the dashboard page over HTTPS (self-signed CA generated on first
boot by the init script; root CA downloadable at /ca.crt), keeps a SQLite
dataset of joined devices and their readings (fed by ChirpStack MQTT
uplink/join events, with retention pruning to bound eMMC wear), renders
parameter time-series charts straight from that dataset, and submits
set-parameters as ChirpStack downlinks.
Only the Python standard library plus paho-mqtt (optional, for ingest)
are used. No separate time-series daemon: LoRaWAN write rates (seconds
to minutes per device) make SQLite the leanest fit for a small gateway.
"""

import argparse
import base64
import fcntl
import json
import os
import re
import socket
import sqlite3
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEFAULT_CONFIG = "/etc/lorawan-portal.conf"
DEFAULT_HTML = "/usr/share/lorawan-portal/index.html"

DEFAULTS = {
    "PORT": "443",
    "HTTP_PORT": "80",
    "BIND": "0.0.0.0",
    "CHIRPSTACK_URL": "http://127.0.0.1:8080",
    "API_TOKEN": "",
    "HTML": DEFAULT_HTML,
    "USE_SSL": "true",
    "SSL_DIR": "/etc/lorawan-portal/ssl",
    "DATASET_DB": "/var/lib/lorawan-portal/dataset.sqlite",
    "MQTT_ENABLED": "true",
    "MQTT_HOST": "127.0.0.1",
    "MQTT_PORT": "1883",
    "MQTT_CLIENT_ID": "lorawan-portal",
    "RETENTION_DAYS": "90",
    "DOWNLINK_FPORT": "10",
    "SET_PARAMS": "",
    "SHUTDOWN_ENABLED": "true",
}

EUI_RE = re.compile(r"^[0-9A-Fa-f]{16}$")
PARAM_RE = re.compile(r"^[A-Za-z0-9_]+$")


def read_config(path):
    cfg = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return cfg


def truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def tcp_open(host, port, timeout=0.5):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def device_model():
    """Board model from the device tree (e.g. 'Hardkernel ODROID-N2Plus')."""
    for path in ("/proc/device-tree/model",
                 "/sys/firmware/devicetree/base/model"):
        try:
            with open(path, "rb") as f:
                return f.read().split(b"\x00")[0].decode(errors="replace").strip()
        except OSError:
            continue
    return ""


SIOCGIFADDR = 0x8915


def ipv4_addresses(ifname):
    """IPv4 addresses of an interface via SIOCGIFADDR (stdlib only)."""
    addrs = []
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            req = struct.pack("256s", ifname.encode()[:15])
            res = fcntl.ioctl(sock.fileno(), SIOCGIFADDR, req)
            addrs.append(socket.inet_ntoa(res[20:24]))
        finally:
            sock.close()
    except OSError:
        pass
    return addrs


def ipv6_addresses(ifname):
    """IPv6 addresses of an interface from /proc/net/if_inet6."""
    addrs = []
    try:
        with open("/proc/net/if_inet6") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 6 and parts[5] == ifname:
                    addrs.append(socket.inet_ntop(socket.AF_INET6,
                                                  bytes.fromhex(parts[0])))
    except OSError:
        pass
    return addrs


def network_info():
    """Report the wired interface(s) with their IPv4/IPv6 addresses."""
    interfaces = []
    try:
        names = sorted(os.listdir("/sys/class/net"))
    except OSError:
        names = []
    for name in names:
        if name == "lo":
            continue
        try:
            with open(f"/sys/class/net/{name}/operstate") as f:
                operstate = f.read().strip()
        except OSError:
            operstate = "unknown"
        try:
            with open(f"/sys/class/net/{name}/address") as f:
                mac = f.read().strip()
        except OSError:
            mac = ""
        interfaces.append({
            "name": name,
            "mac": mac,
            "up": operstate == "up",
            "operstate": operstate,
            "ipv4": ipv4_addresses(name),
            "ipv6": ipv6_addresses(name),
        })
    return interfaces


def chirpstack_count(base_url, token, resource):
    """Return (count, error). Uses the REST API when a token is configured."""
    if not token:
        return None, "no API token configured"
    url = f"{base_url.rstrip('/')}/api/v4/{resource}?limit=1"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            data = json.load(response)
        if "totalCount" in data:
            return int(data["totalCount"]), None
        return len(data.get("result", [])), None
    except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
        return None, str(exc)


def pick(d, *names):
    """Case-insensitive dict lookup over several candidate key spellings."""
    if not isinstance(d, dict):
        return None
    lowered = {str(k).lower(): v for k, v in d.items()}
    for name in names:
        if name.lower() in lowered:
            return lowered[name.lower()]
    return None


def flatten_numeric(obj, prefix="", out=None):
    """Flatten nested decoded-object JSON to {name: number} (one level joins)."""
    if out is None:
        out = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            name = f"{prefix}_{key}" if prefix else str(key)
            if isinstance(value, dict):
                flatten_numeric(value, name, out)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                out[name] = value
            if len(out) >= 50:
                break
    return out


def parse_ts_epoch(value):
    """ISO-8601 timestamp -> epoch seconds; falls back to now."""
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except (ValueError, TypeError, AttributeError):
        return int(time.time())


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class Dataset:
    """SQLite dataset: one row per joined device, one row per uplink reading.

    Readings older than the retention window are pruned (at startup and
    hourly from the ingest thread) to bound database size and eMMC wear.
    """

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS devices (
                       dev_eui TEXT PRIMARY KEY, application_id TEXT,
                       first_seen TEXT, last_seen TEXT, last_join TEXT,
                       join_count INTEGER DEFAULT 0, joined INTEGER DEFAULT 0)""")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS readings (
                       id INTEGER PRIMARY KEY AUTOINCREMENT, dev_eui TEXT,
                       ts TEXT, ts_epoch INTEGER, params TEXT, rssi REAL,
                       snr REAL, fport INTEGER, gateway_id TEXT, data_b64 TEXT)""")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_readings_dev_ts "
                "ON readings(dev_eui, ts_epoch)")

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    def prune(self, retention_days):
        try:
            days = max(1, int(retention_days))
        except (TypeError, ValueError):
            return
        cutoff = int(time.time()) - days * 86400
        with self.lock, self._connect() as conn:
            conn.execute("DELETE FROM readings WHERE ts_epoch < ?", (cutoff,))

    def record_join(self, dev_eui, application_id, ts):
        with self.lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO devices (dev_eui, application_id, first_seen,
                       last_seen, last_join, join_count, joined)
                   VALUES (?, ?, ?, ?, ?, 1, 1)
                   ON CONFLICT(dev_eui) DO UPDATE SET
                       application_id=excluded.application_id,
                       last_seen=excluded.last_seen,
                       last_join=excluded.last_join,
                       join_count=devices.join_count + 1, joined=1""",
                (dev_eui, application_id, ts, ts, ts))

    def record_uplink(self, dev_eui, application_id, ts, params, rssi, snr,
                      fport, gateway_id, data_b64):
        with self.lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO devices (dev_eui, application_id, first_seen,
                       last_seen, join_count, joined)
                   VALUES (?, ?, ?, ?, 0, 0)
                   ON CONFLICT(dev_eui) DO UPDATE SET
                       application_id=excluded.application_id,
                       last_seen=excluded.last_seen""",
                (dev_eui, application_id, ts, ts))
            conn.execute(
                """INSERT INTO readings (dev_eui, ts, ts_epoch, params, rssi,
                       snr, fport, gateway_id, data_b64)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (dev_eui, ts, parse_ts_epoch(ts), json.dumps(params), rssi,
                 snr, fport, gateway_id, data_b64))

    def list_devices(self):
        with self.lock, self._connect() as conn:
            rows = conn.execute(
                """SELECT d.*, r.params AS last_params, r.ts AS last_reading_ts,
                       r.rssi AS last_rssi, r.snr AS last_snr
                   FROM devices d
                   LEFT JOIN readings r ON r.id = (
                       SELECT id FROM readings WHERE dev_eui = d.dev_eui
                       ORDER BY id DESC LIMIT 1)
                   ORDER BY d.last_seen DESC""").fetchall()
        devices = []
        for row in rows:
            item = dict(row)
            try:
                item["last_params"] = json.loads(item.pop("last_params") or "{}")
            except ValueError:
                item["last_params"] = {}
            devices.append(item)
        return devices

    def device(self, dev_eui):
        for item in self.list_devices():
            if item["dev_eui"].lower() == dev_eui.lower():
                return item
        return None

    def series(self, dev_eui, param, hours):
        """Time-series points [{t: epoch_ms, v: number}] from the dataset."""
        try:
            hours = max(1, int(hours))
        except (TypeError, ValueError):
            hours = 24
        since = int(time.time()) - hours * 3600
        points = []
        with self.lock, self._connect() as conn:
            rows = conn.execute(
                """SELECT ts_epoch, params FROM readings
                   WHERE dev_eui = ? AND ts_epoch >= ?
                   ORDER BY ts_epoch""", (dev_eui, since)).fetchall()
        for row in rows:
            try:
                params = json.loads(row["params"] or "{}")
            except ValueError:
                continue
            value = params.get(param)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                points.append({"t": int(row["ts_epoch"]) * 1000, "v": value})
        return points


def extract_uplink(topic_eui, payload):
    """Normalize a ChirpStack uplink/join JSON payload (defensive key handling)."""
    info = pick(payload, "deviceInfo", "device_info") or {}
    dev_eui = (pick(info, "devEUI", "dev_eui", "devEui")
               or pick(payload, "devEUI", "dev_eui", "devEui") or topic_eui)
    app_id = pick(info, "applicationID", "applicationId", "application_id") or ""
    obj = payload.get("object")
    params = flatten_numeric(obj) if isinstance(obj, dict) else {}
    rx_info = pick(payload, "rxInfo", "rx_info") or []
    rx0 = rx_info[0] if isinstance(rx_info, list) and rx_info else {}
    rssi = pick(rx0, "rssi")
    snr = pick(rx0, "snr")
    gateway_id = pick(rx0, "gatewayID", "gatewayId", "gateway_id") or ""
    fport = pick(payload, "fPort", "f_port")
    data = payload.get("data") or ""
    if not params:
        fallback = {}
        if rssi is not None:
            fallback["rssi"] = float(rssi)
        if snr is not None:
            fallback["snr"] = float(snr)
        if fport is not None:
            fallback["fport"] = int(fport)
        if isinstance(data, str) and data:
            try:
                fallback["data_len"] = len(base64.b64decode(data))
            except Exception:
                fallback["data_len"] = len(data)
        params = fallback
    ts = pick(payload, "time", "timestamp") or now_iso()
    return {
        "dev_eui": str(dev_eui), "application_id": str(app_id), "ts": str(ts),
        "params": params, "rssi": rssi, "snr": snr, "fport": fport,
        "gateway_id": str(gateway_id), "data_b64": data if isinstance(data, str) else "",
    }


def mqtt_loop(cfg, dataset):
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        print("lorawan-portal: paho-mqtt not available, ingest disabled",
              file=sys.stderr)
        return

    last_prune = time.monotonic()

    def maybe_prune():
        nonlocal last_prune
        if time.monotonic() - last_prune > 3600:
            last_prune = time.monotonic()
            dataset.prune(cfg.get("RETENTION_DAYS", "90"))

    def on_message(_client, _userdata, msg):
        parts = msg.topic.split("/")
        # application/{app}/device/{eui}/event/{up|join}
        if len(parts) < 5 or parts[0] != "application" or parts[2] != "device":
            return
        topic_eui, event = parts[3], parts[-1]
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        try:
            reading = extract_uplink(topic_eui, payload)
            if event == "join":
                dataset.record_join(reading["dev_eui"],
                                    reading["application_id"], reading["ts"])
            elif event == "up":
                dataset.record_uplink(
                    reading["dev_eui"], reading["application_id"], reading["ts"],
                    reading["params"], reading["rssi"], reading["snr"],
                    reading["fport"], reading["gateway_id"], reading["data_b64"])
                maybe_prune()
        except Exception as exc:  # keep ingest alive on malformed events
            print(f"lorawan-portal: ingest error: {exc}", file=sys.stderr)

    client = mqtt.Client(client_id=cfg["MQTT_CLIENT_ID"])
    client.on_message = on_message
    while True:
        try:
            client.connect(cfg["MQTT_HOST"], int(cfg["MQTT_PORT"]), 60)
            client.subscribe("application/+/device/+/event/up", qos=1)
            client.subscribe("application/+/device/+/event/join", qos=1)
            client.loop_forever(retry_first_connection=True)
        except Exception as exc:
            print(f"lorawan-portal: MQTT reconnect: {exc}", file=sys.stderr)
            time.sleep(5)


def enqueue_downlink(cfg, dev_eui, application_id, params, fport):
    """Submit set-parameters as a ChirpStack downlink. Returns (ok, message).

    Primary path is the ChirpStack REST queue API (needs API_TOKEN);
    payload is JSON text on the configured FPort.
    """
    payload = json.dumps(params).encode()
    data_b64 = base64.b64encode(payload).decode()
    token = cfg.get("API_TOKEN", "")
    if token:
        url = f"{cfg['CHIRPSTACK_URL'].rstrip('/')}/api/v4/devices/{dev_eui}/queue"
        body = {"queueItem": {"devEUI": dev_eui, "confirmed": False,
                              "fPort": int(fport), "data": data_b64}}
        request = urllib.request.Request(
            url, data=json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"Bearer {token}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                response.read()
            return True, "queued via ChirpStack API"
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return False, f"ChirpStack API error: {exc}"
    # Fallback: MQTT command topic (needs the dataset application id).
    if not application_id:
        return False, "no API token configured and application id unknown"
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        return False, "no API token configured and paho-mqtt unavailable"
    command = {"devEUI": dev_eui, "confirmed": False,
               "fPort": int(fport), "data": data_b64}
    topic = f"application/{application_id}/device/{dev_eui}/command/down"
    client = mqtt.Client(client_id=f"{cfg['MQTT_CLIENT_ID']}-tx")
    client.connect(cfg["MQTT_HOST"], int(cfg["MQTT_PORT"]), 10)
    client.publish(topic, json.dumps(command), qos=1).wait_for_publish(5)
    client.disconnect()
    return True, "queued via MQTT command topic"


class RedirectHandler(BaseHTTPRequestHandler):
    """Plain-HTTP listener: redirect every request to HTTPS (port 443)."""

    server_version = "lorawan-portal-redirect"

    def _redirect(self):
        host = (self.headers.get("Host") or "").split(":")[0] or "127.0.0.1"
        self.send_response(301)
        self.send_header("Location", f"https://{host}{self.path}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = _redirect
    do_HEAD = _redirect
    do_POST = _redirect
    do_PUT = _redirect
    do_DELETE = _redirect

    def log_message(self, fmt, *args):
        pass


class PortalHandler(BaseHTTPRequestHandler):
    server_version = "LoRaWANPortal/1.1"

    def _send(self, code, body, content_type, extra_headers=None):
        payload = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, code, obj):
        self._send(code, json.dumps(obj), "application/json")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        cfg = self.server.portal_config
        dataset = self.server.portal_dataset
        query = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            html_path = Path(cfg["HTML"])
            if html_path.is_file():
                self._send(200, html_path.read_text(encoding="utf-8"),
                           "text/html; charset=utf-8")
            else:
                self._send(200, "<h1>LoRaWAN portal</h1><p>Dashboard not installed.</p>",
                           "text/html; charset=utf-8")
        elif path == "/healthz":
            self._send(200, "ok\n", "text/plain; charset=utf-8")
        elif path == "/ca.crt":
            ca = Path(cfg["SSL_DIR"]) / "ca.crt"
            if ca.is_file():
                self._send(200, ca.read_bytes(), "application/x-x509-ca-cert",
                           {"Content-Disposition": 'attachment; filename="lorawan-portal-ca.crt"'})
            else:
                self._send(404, "CA certificate not found (generated on first boot)\n",
                           "text/plain; charset=utf-8")
        elif path == "/api/status":
            base = cfg["CHIRPSTACK_URL"]
            parsed_url = urllib.parse.urlparse(base)
            host = parsed_url.hostname or "127.0.0.1"
            port = parsed_url.port or 80
            gateways, gw_err = chirpstack_count(base, cfg["API_TOKEN"], "gateways")
            devices, dev_err = chirpstack_count(base, cfg["API_TOKEN"], "devices")
            self._send_json(200, {
                "model": device_model(),
                "network": network_info(),
                "chirpstack": {"reachable": tcp_open(host, port), "url": base},
                "gateways": gateways,
                "devices": devices,
                "errors": {"gateways": gw_err, "devices": dev_err},
                "api_token_configured": bool(cfg["API_TOKEN"]),
            })
        elif path == "/api/devices":
            if dataset is None:
                self._send_json(503, {"error": "dataset unavailable"})
            else:
                self._send_json(200, {"devices": dataset.list_devices()})
        elif path.startswith("/api/devices/"):
            parts = path.split("/")
            dev_eui = parts[3] if len(parts) > 3 else ""
            if not EUI_RE.match(dev_eui):
                self._send_json(400, {"error": "invalid DevEUI"})
                return
            if dataset is None:
                self._send_json(503, {"error": "dataset unavailable"})
                return
            if len(parts) == 4:
                device = dataset.device(dev_eui)
                if device is None:
                    self._send_json(404, {"error": "device not in dataset"})
                    return
                latest = device.get("last_params") or {}
                read_only = [{"name": k, "value": v}
                             for k, v in list(latest.items())[:4]]
                configured = [p.strip() for p in cfg.get("SET_PARAMS", "").split(",")
                              if p.strip()]
                device["read_only"] = read_only
                device["settable_params"] = configured or list(latest.keys())
                device.pop("last_params", None)
                device["latest_params"] = latest
                self._send_json(200, device)
            elif len(parts) == 5 and parts[4] == "series":
                param = (query.get("param") or [""])[0]
                hours = (query.get("hours") or ["24"])[0]
                if not PARAM_RE.match(param):
                    self._send_json(400, {"error": "invalid parameter name"})
                    return
                points = dataset.series(dev_eui, param, hours)
                self._send_json(200, {"dev_eui": dev_eui, "param": param, "points": points})
            else:
                self._send(404, "not found\n", "text/plain; charset=utf-8")
        else:
            self._send(404, "not found\n", "text/plain; charset=utf-8")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        parts = parsed.path.split("/")
        cfg = self.server.portal_config
        dataset = self.server.portal_dataset

        if parsed.path == "/api/shutdown":
            if not truthy(cfg.get("SHUTDOWN_ENABLED", "true")):
                self._send_json(403, {"error": "shutdown disabled"})
                return
            # Require a custom header so a cross-site form post cannot
            # trigger a shutdown (CSRF mitigation).
            if (self.headers.get("X-Requested-With") or "") != "lorawan-portal":
                self._send_json(403, {"error": "missing request header"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                self._send_json(400, {"error": "invalid JSON body"})
                return
            if (body.get("confirm") or "") != "shutdown":
                self._send_json(400, {"error": "confirmation required"})
                return
            self._send_json(200, {"message": "shutdown initiated"})
            # Detach so the response is flushed before the system halts.
            subprocess.Popen(
                ["/bin/sh", "-c", "sleep 1; /sbin/shutdown -h now"],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return

        if not (len(parts) == 5 and parts[1] == "api" and parts[2] == "devices"
                and parts[4] == "set"):
            self._send(404, "not found\n", "text/plain; charset=utf-8")
            return
        dev_eui = parts[3]
        if not EUI_RE.match(dev_eui):
            self._send_json(400, {"error": "invalid DevEUI"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "invalid JSON body"})
            return
        params = body.get("params") or {}
        if not isinstance(params, dict) or not params:
            self._send_json(400, {"error": "params object required"})
            return
        fport = body.get("fPort") or cfg.get("DOWNLINK_FPORT", "10")
        application_id = ""
        if dataset is not None:
            device = dataset.device(dev_eui)
            application_id = (device or {}).get("application_id") or ""
        ok, message = enqueue_downlink(cfg, dev_eui, application_id, params, fport)
        self._send_json(200 if ok else 502,
                        {"status": "queued" if ok else "error", "message": message,
                         "dev_eui": dev_eui, "f_port": int(fport), "params": params})

    def log_message(self, fmt, *args):
        # Keep the build/rootfs console quiet; status is available via /healthz.
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-c", "--config", default=DEFAULT_CONFIG)
    parser.add_argument("-p", "--port", type=int, default=None,
                        help="override the PORT from the config file")
    args = parser.parse_args()

    cfg = read_config(args.config)
    if args.port is not None:
        cfg["PORT"] = str(args.port)

    dataset = None
    try:
        dataset = Dataset(cfg["DATASET_DB"])
        dataset.prune(cfg.get("RETENTION_DAYS", "90"))
    except (OSError, sqlite3.Error) as exc:
        print(f"lorawan-portal: dataset unavailable: {exc}", file=sys.stderr)
        dataset = None

    if dataset is not None and truthy(cfg.get("MQTT_ENABLED", "true")):
        threading.Thread(target=mqtt_loop, args=(cfg, dataset),
                         daemon=True).start()

    # Plain HTTP on the default port 80, redirecting everything to HTTPS.
    http_port = int(cfg.get("HTTP_PORT", "0") or 0)
    if http_port:
        try:
            redirect = ThreadingHTTPServer((cfg["BIND"], http_port),
                                           RedirectHandler)
        except OSError as exc:
            print(f"lorawan-portal: HTTP redirect on :{http_port} disabled: {exc}",
                  file=sys.stderr)
        else:
            threading.Thread(target=redirect.serve_forever,
                             daemon=True).start()
            print(f"lorawan-portal: redirecting HTTP :{http_port} "
                  f"to HTTPS :{cfg['PORT']}", file=sys.stderr)

    server = ThreadingHTTPServer((cfg["BIND"], int(cfg["PORT"])), PortalHandler)
    server.portal_config = cfg
    server.portal_dataset = dataset

    if truthy(cfg.get("USE_SSL", "true")):
        ssl_dir = Path(cfg["SSL_DIR"])
        cert, key = ssl_dir / "server.crt", ssl_dir / "server.key"
        if cert.is_file() and key.is_file():
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(str(cert), str(key))
            server.socket = context.wrap_socket(server.socket, server_side=True)
        else:
            print("lorawan-portal: TLS certs missing, serving plain HTTP "
                  "(init script generates them on first boot)", file=sys.stderr)

    server.serve_forever()


if __name__ == "__main__":
    main()
