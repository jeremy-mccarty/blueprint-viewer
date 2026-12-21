"""Authenticated loopback control channel. Off unless the app is started with --control.

Protocol: newline-delimited JSON over TCP on 127.0.0.1.
  request  {"id": any, "token": "...", "cmd": "graph.load", "params": {...}}
  reply    {"id": echoed, "ok": true, "result": {...}} | {"id": ..., "ok": false, "error": {"code", "message"}}
Everything is a registry command; there are no other verbs. See TESTING.md.
"""
import hmac
import json
import os
import secrets

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QHostAddress, QTcpServer
from PySide6.QtWidgets import QApplication

from app.agent import registry
from app.agent.client import default_path

MAX_LINE = 16 * 1024 * 1024


def _error(rid, code, message) -> dict:
    return {"id": rid, "ok": False, "error": {"code": code, "message": message}}


class Control(QObject):
    def __init__(self, win, path=None):
        super().__init__(win)
        self.win, self.token = win, secrets.token_urlsafe(24)
        self.server = QTcpServer(self)
        if not self.server.listen(QHostAddress.LocalHost, 0):
            raise RuntimeError(f"control channel: {self.server.errorString()}")
        self.server.newConnection.connect(self._accept)
        self._bufs = {}
        self.path = self._write_discovery(path)
        QApplication.instance().aboutToQuit.connect(self.close)

    def _write_discovery(self, path):
        path = os.path.abspath(path) if path else str(default_path())
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        info = {"host": "127.0.0.1", "port": self.server.serverPort(), "token": self.token, "pid": os.getpid()}
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        if hasattr(os, "fchmod"):  # not on Windows before Python 3.13
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(info, f)
        return path

    def close(self):
        self.server.close()
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass

    # ---- transport
    def _accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            self._bufs[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._bufs.pop(s, None))

    def _send(self, sock, reply, close=False):
        sock.write(json.dumps(reply, default=str).encode() + b"\n")
        sock.flush()
        if close:
            sock.disconnectFromHost()

    def _read(self, sock):
        if sock not in self._bufs:
            return
        self._bufs[sock] += bytes(sock.readAll())
        while sock in self._bufs and b"\n" in self._bufs[sock]:
            line, self._bufs[sock] = self._bufs[sock].split(b"\n", 1)
            if line.strip():
                reply, close = self.handle(line)
                self._send(sock, reply, close)
        if sock in self._bufs and len(self._bufs[sock]) > MAX_LINE:
            self._send(sock, _error(None, "bad_request", "request line exceeds 16 MiB"), close=True)
            self._bufs.pop(sock, None)

    def handle(self, raw) -> tuple:
        """-> (reply, close_connection)"""
        try:
            req = json.loads(raw)
            if not isinstance(req, dict):
                raise ValueError("request must be a JSON object")
        except ValueError as exc:
            return _error(None, "bad_request", f"malformed request: {exc}"), False
        rid = req.get("id")
        token = req.get("token")
        if not isinstance(token, str) or not hmac.compare_digest(token.encode(), self.token.encode()):
            return _error(rid, "unauthorized", "missing or wrong token"), True
        cmd = req.get("cmd")
        if not isinstance(cmd, str):
            return _error(rid, "bad_request", "'cmd' must be a string"), False
        try:
            return {"id": rid, "ok": True, "result": registry.run(self.win, cmd, req.get("params"))}, False
        except registry.CommandError as exc:
            return _error(rid, exc.code, exc.message), False
