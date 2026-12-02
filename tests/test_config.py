import pytest

from config import allow_loopback_testing


def test_allow_loopback_testing_enabled_in_development(monkeypatch):
    monkeypatch.setenv("LYRAX_ENV", "development")
    monkeypatch.setenv("LYRAX_DEV_ALLOW_LOOPBACK", "true")

    assert allow_loopback_testing()


def test_allow_loopback_testing_disabled_without_flag(monkeypatch):
    monkeypatch.setenv("LYRAX_ENV", "development")
    monkeypatch.delenv("LYRAX_DEV_ALLOW_LOOPBACK", raising=False)

    assert not allow_loopback_testing()


def test_allow_loopback_testing_ignored_in_production(monkeypatch):
    monkeypatch.setenv("LYRAX_ENV", "production")
    monkeypatch.setenv("LYRAX_DEV_ALLOW_LOOPBACK", "true")

    assert not allow_loopback_testing()
