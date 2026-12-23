"""Static contracts for the desktop shell added in step 4."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "desktop"


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_settings_expose_rescue_and_shield_toggles() -> None:
    settings = read("renderer/pages/settings.js")
    assert 'toggle("task_lock"' in settings
    assert 'toggle("shadow_mode"' in settings
    assert 'toggle("os_shield"' in settings
    assert "only silence its own cards and growls" in settings
    assert "Other apps' notifications stay on" in settings
    assert "read in memory only, never saved" in settings
    welcome = read("renderer/welcome.js")
    assert "Automation" in welcome and "Firefox does not provide a site host" in welcome
    assert "read in memory only, never saved" in welcome


def test_rescue_card_contract_and_single_tray() -> None:
    app = read("renderer/app.js")
    for text in ("Still on task?", "Take me back", "I'm fine", "Allow this", "rescue_response"):
        assert text in app
    assert "shadow_mode" in app
    main = read("main.js")
    assert main.count("new Tray(") == 1
    assert "shield_off" in main
    assert 'cmd: "shutdown"' in main
    assert "Flow shield on" in main and "Rescue quiet" in main
    today = read("renderer/pages/today.js")
    assert "Flow shield on" in today


def test_mock_data_has_new_settings_and_states() -> None:
    data = json.loads(read("renderer/mock-data.json"))
    assert data["settings"]["shadow_mode"] is True
    assert data["settings"]["task_lock"] is True
    assert data["settings"]["os_shield"] is False
    assert data["live"]["rescue"] == "watching"
    assert data["live"]["shield"] is False
    assert data["live"]["quiet"] is False
