#!/usr/bin/env python3
"""Host-side smoke test for the LoRaWAN portal (no target hardware needed).

Run: python3 scripts/test-portal.py

Covers: /, /healthz, /api/status, /ca.crt download, joined-device dataset
(/api/devices), read-only/settable parameters, InfluxDB series proxy,
and set-parameter downlink submission (captured by a fake ChirpStack).
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORTAL = HERE.parent / "recipes-lorawan/lorawan-portal/files/lorawan-portal.py"
HTML = HERE.parent / "recipes-lorawan/lorawan-portal/files/index.html"

captured = {"queue": [], "writes": []}


class FakeBackend(BaseHTTPRequestHandler):
    """Fake ChirpStack REST API + fake InfluxDB on one port (by path)."""

    def do_GET(self):
        if self.path.startswith("/query"):
            body = json.dumps({"results": [{"series": [{"columns": ["time", "temperature"],
                                                          "values": [[1720000000000000000, 21.5],
                                                                     [1720000060000000000, 22.0]]}]}]}).encode()
        else:
            body = json.dumps({"result": [{"id": "x"}], "totalCount": 2}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        if self.path.startswith("/write"):
            captured["writes"].append(body.decode())
        elif "/queue" in self.path:
            captured["queue"].append(json.loads(body))
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_up(port, tries=40):
    for _ in range(tries):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=0.2)
            return True
        except Exception:
            time.sleep(0.05)
    return False


def main():
    fake_port = free_port()
    fake = ThreadingHTTPServer(("127.0.0.1", fake_port), FakeBackend)
    threading.Thread(target=fake.serve_forever, daemon=True).start()

    # Seed the dataset exactly as the MQTT ingest would after a join+uplink.
    spec = importlib.util.spec_from_file_location("portal_under_test", PORTAL)
    portal_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(portal_mod)

    portal_port = free_port()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        db_path = tmp / "dataset.sqlite"
        ds = portal_mod.Dataset(str(db_path))
        ds.record_join("0102030405060708", "app-1", "2026-12-19T00:00:00+00:00")
        ds.record_uplink(
            "0102030405060708", "app-1", "2026-12-19T00:01:00+00:00",
            {"temperature": 21.5, "humidity": 40, "battery": 87,
             "pressure": 1013, "extra_param": 1},
            -80.0, 7.5, 10, "gw1", "AQID")

        ssl_dir = tmp / "ssl"
        ssl_dir.mkdir()
        (ssl_dir / "ca.crt").write_text("-----BEGIN CERTIFICATE-----\nFAKECA\n-----END CERTIFICATE-----\n")

        cfg = tmp / "portal.conf"
        cfg.write_text(
            f"BIND=127.0.0.1\nPORT={portal_port}\n"
            f"CHIRPSTACK_URL=http://127.0.0.1:{fake_port}\n"
            "API_TOKEN=test-token\n"
            "USE_SSL=false\n"
            f"SSL_DIR={ssl_dir}\n"
            f"DATASET_DB={db_path}\n"
            "MQTT_ENABLED=false\n"
            f"INFLUX_URL=http://127.0.0.1:{fake_port}\n"
            f"HTML={HTML}\n"
        )
        proc = subprocess.Popen(
            [sys.executable, str(PORTAL), "-c", str(cfg)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            assert wait_up(portal_port), "portal did not start"

            page = urllib.request.urlopen(f"http://127.0.0.1:{portal_port}/").read().decode()
            assert "LoRaWAN Portal" in page, "dashboard HTML missing"
            assert "/ca.crt" in page, "CA download button missing"

            status = json.load(urllib.request.urlopen(
                f"http://127.0.0.1:{portal_port}/api/status"))
            assert status["gateways"] == 2, status
            assert status["devices"] == 2, status
            assert status["api_token_configured"] is True, status
            assert status["chirpstack"]["reachable"] is True, status

            ca = urllib.request.urlopen(f"http://127.0.0.1:{portal_port}/ca.crt").read().decode()
            assert "FAKECA" in ca, "CA download failed"

            devices = json.load(urllib.request.urlopen(
                f"http://127.0.0.1:{portal_port}/api/devices"))["devices"]
            assert devices and devices[0]["dev_eui"] == "0102030405060708", devices
            assert devices[0]["joined"] == 1 and devices[0]["join_count"] == 1, devices

            detail = json.load(urllib.request.urlopen(
                f"http://127.0.0.1:{portal_port}/api/devices/0102030405060708"))
            assert len(detail["read_only"]) == 4, detail
            assert detail["read_only"][0] == {"name": "temperature", "value": 21.5}, detail
            assert "temperature" in detail["settable_params"], detail

            series = json.load(urllib.request.urlopen(
                f"http://127.0.0.1:{portal_port}/api/devices/0102030405060708"
                "/series?param=temperature&hours=24"))
            assert len(series["points"]) == 2, series

            req = urllib.request.Request(
                f"http://127.0.0.1:{portal_port}/api/devices/0102030405060708/set",
                data=json.dumps({"params": {"temperature": 22.5}}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            res = json.load(urllib.request.urlopen(req))
            assert res["status"] == "queued", res
            assert captured["queue"], "downlink was not submitted to ChirpStack"
            item = captured["queue"][0]["queueItem"]
            assert item["devEUI"] == "0102030405060708" and item["fPort"] == 10, item

            print("PASS: status, CA download, dataset, series and downlink OK")
        finally:
            proc.terminate()
            proc.wait(timeout=5)
            fake.shutdown()


if __name__ == "__main__":
    main()
