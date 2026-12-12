from __future__ import annotations

import pytest

from greeninvest.pages.methodology import PUBLIC_MODE_ENV, public_mode_enabled


@pytest.mark.parametrize("value", ("1", "true", "TRUE", "yes", "on"))
def test_public_mode_accepts_explicit_truthy_values(monkeypatch, value: str) -> None:
    monkeypatch.setenv(PUBLIC_MODE_ENV, value)
    assert public_mode_enabled()


@pytest.mark.parametrize("value", ("", "0", "false", "no", "off", "local"))
def test_public_mode_is_off_without_an_explicit_truthy_value(
    monkeypatch,
    value: str,
) -> None:
    monkeypatch.setenv(PUBLIC_MODE_ENV, value)
    assert not public_mode_enabled()
