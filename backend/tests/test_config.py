import pytest

from app.config import Settings


def test_cors_origins_parse_exact_comma_separated_values():
    settings = Settings(cors_allowed_origins=" https://studio.example , https://preview.example/ ")
    assert settings.cors_origins == [
        "https://studio.example",
        "https://preview.example",
    ]


def test_cors_origins_reject_wildcard_with_credentials():
    settings = Settings(cors_allowed_origins="*")
    with pytest.raises(ValueError, match="exact origins"):
        _ = settings.cors_origins
