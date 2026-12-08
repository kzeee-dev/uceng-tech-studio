import logging

from app import ai


def test_gemini_error_detail_is_logged_and_api_key_is_redacted(monkeypatch, caplog):
    secret = "test-gemini-secret"
    monkeypatch.setattr(ai.settings, "gemini_api_key", secret)
    with caplog.at_level(logging.ERROR):
        error = ai._gemini_failure(RuntimeError(f"request failed with token {secret}"))

    assert "RuntimeError" in str(error)
    assert "request failed" in str(error)
    assert secret not in str(error)
    assert secret not in caplog.text
    assert "[REDACTED]" in caplog.text


def test_gemini_error_detail_is_bounded(monkeypatch):
    monkeypatch.setattr(ai.settings, "gemini_api_key", "")
    error = ai._gemini_failure(RuntimeError("x" * 1000))
    assert len(str(error)) < 450
