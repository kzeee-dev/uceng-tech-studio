from app import ai


class ProviderError(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def test_gemini_retries_temporary_errors_then_succeeds(monkeypatch):
    calls = {"count": 0}

    class Models:
        def generate_content(self, **kwargs):
            calls["count"] += 1
            if calls["count"] < 3:
                raise ProviderError("temporarily unavailable", 503)
            return "ok"

    class Client:
        def __init__(self, **kwargs):
            self.models = Models()

    monkeypatch.setattr(ai.genai, "Client", Client)
    monkeypatch.setattr(ai.time, "sleep", lambda _: None)
    assert ai._generate_content("test") == "ok"
    assert calls["count"] == 3


def test_gemini_does_not_retry_non_transient_errors(monkeypatch):
    calls = {"count": 0}

    class Models:
        def generate_content(self, **kwargs):
            calls["count"] += 1
            raise ProviderError("invalid request", 400)

    class Client:
        def __init__(self, **kwargs):
            self.models = Models()

    monkeypatch.setattr(ai.genai, "Client", Client)
    monkeypatch.setattr(ai.time, "sleep", lambda _: None)
    try:
        ai._generate_content("test")
    except RuntimeError as exc:
        assert "invalid request" in str(exc)
    else:
        raise AssertionError("Expected non-transient provider error")
    assert calls["count"] == 1


def test_gemini_retry_exhaustion_returns_diagnostic(monkeypatch):
    calls = {"count": 0}

    class Models:
        def generate_content(self, **kwargs):
            calls["count"] += 1
            raise ProviderError("service overloaded", 503)

    class Client:
        def __init__(self, **kwargs):
            self.models = Models()

    monkeypatch.setattr(ai.genai, "Client", Client)
    monkeypatch.setattr(ai.time, "sleep", lambda _: None)
    try:
        ai._generate_content("test")
    except RuntimeError as exc:
        assert "service overloaded" in str(exc)
        assert "503" in str(exc) or "ProviderError" in str(exc)
    else:
        raise AssertionError("Expected retries to be exhausted")
    assert calls["count"] == 3
