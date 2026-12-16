"""FastAPI route tests for catalog, pieces, voice stub, and SSE streaming."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from fastapi.testclient import TestClient

from rfb.app import create_app
from rfb.config import RFBConfig


def test_catalog_and_piece_endpoints(isolated_config: RFBConfig) -> None:
    app = create_app(isolated_config)
    client = TestClient(app)

    cat_resp = client.get("/api/catalog")
    assert cat_resp.status_code == 200
    cat = cat_resp.json()
    assert cat["total_pieces"] == 3
    ids = {p["id"] for p in cat["pieces"]}
    assert ids == {
        "examples__greensleeves_jazz_waltz",
        "examples__ii_v_i_study",
        "examples__jazz_blues_etude",
    }
    assert not any(pid.endswith("_template") for pid in ids)

    greensleeves = client.get("/api/pieces/examples__greensleeves_jazz_waltz").json()
    assert len(greensleeves["views"]) == 3

    study = client.get("/api/pieces/examples__ii_v_i_study").json()
    assert len(study["views"]) == 3

    ctx = client.get("/api/pieces/examples__ii_v_i_study/context?mode=full").json()
    assert "ii–V–I Study" in ctx["context_text"]
    assert "Guide-Tone Lock" in ctx["context_text"]


def test_voice_v2_scaffold_returns_501(isolated_config: RFBConfig) -> None:
    app = create_app(isolated_config)
    client = TestClient(app)

    caps = client.get("/api/voice/capabilities").json()
    assert caps["voice_enabled"] is False
    assert caps["requires_secure_context"] is True

    resp = client.post(
        "/api/voice/transcribe",
        files={"file": ("clip.webm", b"fake-audio", "audio/webm")},
    )
    assert resp.status_code == 501
    assert resp.json()["voice_enabled"] is False


def test_chat_stream_sse_framing(isolated_config: RFBConfig) -> None:
    app = create_app(isolated_config)

    async def fake_token_stream() -> AsyncIterator[str]:
        yield "Try "
        yield "F-A-C-E."

    def fake_stream_chat(*args: Any, **kwargs: Any):
        return "agy", "mock-model", fake_token_stream()

    app.state.provider_router.stream_chat = fake_stream_chat  # type: ignore[method-assign]
    client = TestClient(app)

    resp = client.post(
        "/api/chat/stream",
        json={
            "messages": [{"role": "user", "content": "Give me a voicing for bar 1"}],
            "piece_id": "examples__ii_v_i_study",
            "context_mode": "chords",
            "response_style": "concise_spoken",
        },
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]
    body = resp.text
    assert "event: meta" in body
    assert '"context_mode": "chords"' in body
    assert "event: delta" in body
    assert '"text": "Try "' in body
    assert "event: done" in body
