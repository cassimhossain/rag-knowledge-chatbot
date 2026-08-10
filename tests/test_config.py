"""
Tests that importing configuration never crashes.

The original version raised at import time when OPENAI_API_KEY was missing,
which meant a fresh clone greeted the user with a stack trace instead of the
instructions for fixing it.
"""

import pytest

import config


def test_importing_config_does_not_raise_without_a_key():
    # Reaching this line at all is the assertion: conftest imported the module.
    assert hasattr(config, "OPENAI_API_KEY")


def test_require_api_key_explains_the_fix_when_unset(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", None)
    with pytest.raises(RuntimeError) as exc:
        config.require_api_key()
    assert ".env" in str(exc.value)


def test_require_api_key_returns_the_key_when_set(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test-123")
    assert config.require_api_key() == "sk-test-123"


def test_chunk_overlap_is_smaller_than_chunk_size():
    assert config.CHUNK_OVERLAP < config.CHUNK_SIZE
