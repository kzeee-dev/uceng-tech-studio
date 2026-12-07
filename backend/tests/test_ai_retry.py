from types import SimpleNamespace

import pytest

from app import ai


class FakeAPIError(Exception):
    def __init__(self, code, message="simulated API error"):
        super().__init__(message)
        self.code = code


def test_generate_content_retries_temporary_error(monkeypatch):
    calls = []
    sleeps = []

    class FakeModels:
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                raise FakeAPIError(503)
            return SimpleNamespace(text="Berhasil")

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(ai.settings, "gemini_model", "test-model")
    monkeypatch.setattr(ai.genai, "Client", FakeClient)
    monkeypatch.setattr(ai.time, "sleep", sleeps.append)

    result = ai._generate_content("prompt")

    assert result.text == "Berhasil"
    assert len(calls) == 2
    assert sleeps == [1.5]


def test_generate_content_stops_after_bounded_retries(monkeypatch):
    calls = []
    sleeps = []

    class FakeModels:
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            raise FakeAPIError(503)

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(ai.genai, "Client", FakeClient)
    monkeypatch.setattr(ai.time, "sleep", sleeps.append)

    with pytest.raises(RuntimeError, match="Layanan Gemini sedang sibuk"):
        ai._generate_content("prompt")

    assert len(calls) == 3
    assert sleeps == [1.5, 3.0]


def test_generate_content_does_not_retry_client_errors(monkeypatch):
    calls = []

    class FakeModels:
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            raise FakeAPIError(400, "invalid request")

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(ai.genai, "Client", FakeClient)

    with pytest.raises(RuntimeError, match="HTTP 400"):
        ai._generate_content("prompt")

    assert len(calls) == 1
