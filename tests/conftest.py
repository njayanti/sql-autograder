import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
import sandbox


@pytest.fixture(scope="session", autouse=True)
def mysql_ready():
    st = sandbox.status()
    if not st["ok"]:
        pytest.skip("MySQL/MariaDB tidak tersedia: " + st["error"], allow_module_level=True)
    import store
    store.bootstrap()


class FakeOllama:
    """Server Ollama palsu: /api/tags dan /api/chat. Atur .content, .reject_schema, .models."""
    def __init__(self):
        self.content = json.dumps({"semantic_score": 1.0, "equivalent": True, "issues": [], "feedback": "Bagus.", "focus_spans": []})
        self.reject_schema = False
        self.models = ["qwen2.5:3b"]
        self.chat_calls = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def _send(self, code, obj):
                b = json.dumps(obj).encode(); self.send_response(code)
                self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
                self.end_headers(); self.wfile.write(b)
            def do_GET(self):
                self._send(200, {"models": [{"name": m} for m in outer.models]})
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.chat_calls.append(body)
                if outer.reject_schema and isinstance(body.get("format"), dict):
                    return self._send(400, {"error": "invalid format"})
                self._send(200, {"message": {"role": "assistant", "content": outer.content}})

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}"


@pytest.fixture
def ollama(monkeypatch):
    import llm
    f = FakeOllama()
    monkeypatch.setenv("OLLAMA_HOST", f.url); monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:3b")
    llm._cache.update(t=0.0, v=None)
    yield f
    f.srv.shutdown(); llm._cache.update(t=0.0, v=None)
