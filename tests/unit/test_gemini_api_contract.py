"""Run the real google-genai SDK against a local server.

Mocks cannot show which API version the SDK calls or which exception classes
it raises, and both have changed between SDK releases.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.services import live_transcription_service
from app.services.api_clients.exceptions import (
    LlmAuthenticationError,
    LlmGenerationError,
    LlmRateLimitError,
    TranscriptionAuthenticationError,
    TranscriptionProcessingError,
    TranscriptionRateLimitError,
)
from app.services.api_clients.llm.gemini_client import GeminiClient
from app.services.api_clients.transcription.gemini import GeminiTranscriptionClient

# What Google sends for an invalid key: a 400, not a 401.
INVALID_KEY = (400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.")
FORBIDDEN = (403, "PERMISSION_DENIED", "denied")
RATE_LIMITED = (429, "RESOURCE_EXHAUSTED", "slow down")
BAD_REQUEST = (400, "INVALID_ARGUMENT", "unsupported audio")


@pytest.fixture()
def gemini_server(monkeypatch):
    """Serve one canned response and record the requested paths."""

    class Server(HTTPServer):
        reply = (200, {})
        paths: list = []

        def fail_with(self, error):
            code, status, message = error
            self.reply = (code, {"error": {"code": code, "status": status, "message": message}})

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("content-length") or 0))
            self.server.paths.append(self.path)
            code, payload = self.server.reply
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "0")  # keep the SDK's own retries quick
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = Server(("127.0.0.1", 0), Handler)
    server.paths = []
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    yield server
    server.shutdown()
    server.server_close()


def _transcribe(monkeypatch, tmp_path):
    client = GeminiTranscriptionClient("test-key", {"API_LIMITS": {}})
    # The upload is a separate multi-step protocol; only the Interactions call matters here.
    upload = type("Upload", (), {"name": "files/x", "uri": "https://files/x", "mime_type": "audio/mpeg"})()
    monkeypatch.setattr(client._genai_client.files, "upload", lambda **_: upload)
    monkeypatch.setattr(client._genai_client.files, "delete", lambda **_: None)
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"x")
    with audio.open("rb") as handle:
        return client._call_api(handle, {"transcription_config": {"language_codes": ["en"]}})


def test_live_tokens_use_v1beta(gemini_server):
    gemini_server.reply = (200, {"name": "auth_tokens/abc"})
    client = live_transcription_service._gemini_client("test-key")
    token = client.auth_tokens.create(config={"uses": 1})
    assert token.name == "auth_tokens/abc"
    assert gemini_server.paths == ["/v1beta/auth_tokens"]


@pytest.mark.parametrize("error, expected", [
    (INVALID_KEY, TranscriptionAuthenticationError),
    (FORBIDDEN, TranscriptionAuthenticationError),
    (RATE_LIMITED, TranscriptionRateLimitError),
    (BAD_REQUEST, TranscriptionProcessingError),
])
def test_file_transcription_uses_v1beta_and_maps_errors(
    gemini_server, monkeypatch, tmp_path, error, expected
):
    gemini_server.fail_with(error)
    with pytest.raises(expected) as excinfo:
        _transcribe(monkeypatch, tmp_path)
    if error is BAD_REQUEST:
        assert excinfo.value.status_code == 400  # below 500: the job is not re-queued
    assert "Unexpected error" not in str(excinfo.value)
    assert set(gemini_server.paths) == {"/v1beta/interactions"}


@pytest.mark.parametrize("error, expected", [
    (INVALID_KEY, LlmAuthenticationError),
    (FORBIDDEN, LlmAuthenticationError),
    (RATE_LIMITED, LlmRateLimitError),
    (BAD_REQUEST, LlmGenerationError),
])
def test_text_generation_uses_v1beta_and_maps_errors(gemini_server, error, expected):
    gemini_server.fail_with(error)
    client = GeminiClient("test-key", {})
    with pytest.raises(expected) as excinfo:
        client.generate_text("hi")
    assert "Unexpected error" not in str(excinfo.value)
    assert set(gemini_server.paths) == {"/v1beta/models/gemini-3.0-flash:generateContent"}
