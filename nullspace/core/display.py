"""Small web page for the sign at the entrance. It shows counts only, no plates."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>Otopark</title>
<style>body{margin:0;height:100vh;display:grid;place-content:center;text-align:center;
background:#0b0f0c;color:#fff;font-family:system-ui,sans-serif}
#n{font-size:min(45vmin,calc(130vw/var(--digits,2)));font-weight:800;line-height:1;color:#3ddc84}
#n.full{color:#ff5a4f}#n.off{color:#888}p{font-size:7vmin;margin:0}</style>
<p>BOŞ YER</p><div id="n" class="off">--</div><p id="t">&nbsp;</p><script>
async function tick(){let s;try{s=await(await fetch('/api/status',{cache:'no-store'})).json()}
catch(e){s={ok:false}}const n=document.getElementById('n'),t=document.getElementById('t');
n.textContent=s.ok?s.free:'--';
n.style.setProperty('--digits',n.textContent.length);n.className=!s.ok?'off':s.free?'':'full';
t.textContent=!s.ok?'Bilgi alınamıyor':s.free?'Hoş geldiniz':'DOLU'}
tick();setInterval(tick,2000)</script></html>"""


class DisplayState:
    """Latest counts. They expire, so that the sign never shows an old number."""

    def __init__(self, expires_after=10.0):
        self._lock = threading.Lock()
        self._expires = expires_after
        self._data, self._time = None, 0.0

    def publish(self, total, free):
        with self._lock:
            self._data, self._time = (total, free), time.monotonic()

    def clear(self):
        with self._lock:
            self._data = None

    def status(self):
        with self._lock:
            if self._data is None or time.monotonic() - self._time > self._expires:
                return {"ok": False}
            return {"ok": True, "total": self._data[0], "free": self._data[1]}


class DisplayServer:
    def __init__(self, state, host="127.0.0.1", port=8090):
        class Handler(BaseHTTPRequestHandler):
            timeout = 10  # seconds; half-sent requests must not pile up

            def do_GET(self):
                if self.path == "/":
                    kind, body = "text/html; charset=utf-8", PAGE
                elif self.path == "/api/status":
                    kind, body = "application/json", json.dumps(state.status())
                else:
                    self.send_error(404)
                    return
                body = body.encode()
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        class Server(ThreadingHTTPServer):
            # On Windows this would let two copies of the program share the port.
            allow_reuse_address = os.name != "nt"

        self._server = Server((host, port), Handler)
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, daemon=True, name="display").start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()
