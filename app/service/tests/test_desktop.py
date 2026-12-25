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


def test_demo_database_is_separate_and_only_demo_is_cleared() -> None:
    main = read("main.js")
    assert 'isDemo ? "focus-demo.sqlite" : "focus.sqlite"' in main
    assert "function clearDemoDatabase()" in main
    assert 'if (demo) clearDemoDatabase();' in main
    assert 'for (const suffix of ["", "-wal", "-shm"])' in main
    # The real focus.sqlite is never removed by the app.
    assert 'rmSync(dbPath' in main and "focus.sqlite" in main


def test_login_item_only_in_packaged_installed_app() -> None:
    main = read("main.js")
    assert "app.isPackaged" in main
    assert main.count("setLoginItemSettings(") == 1
    assert "getLoginItemSettings" in main
    assert "/Applications/" in main
    assert "move-to-applications" in main
    assert "login_item" in main
    settings = read("renderer/pages/settings.js")
    assert "Open at login" in settings
    assert "installed app" in settings
    assert "System Settings" in settings and "Login Items" in settings


def test_engine_offline_state_everywhere() -> None:
    main = read("main.js")
    for text in ("engine_status", "Engine offline", "Engine restarting", "setEngineStatus", "enabled: online"):
        assert text in main
    app = read("renderer/app.js")
    assert "engine_status" in app and "engineError" in app
    settings = read("renderer/pages/settings.js")
    assert "Engine offline" in settings
    assert "Loading settings" in settings
    today = read("renderer/pages/today.js")
    assert "pauseButton.disabled = !online" in today
    assert "meetingButton.disabled = !online" in today


def test_preview_caches_real_data_and_clears_pages() -> None:
    bridge = read("renderer/bridge.js")
    assert "const cache = { state: null, day: null, week: null, settings: null }" in bridge
    for key in ("cache.state", "cache.day", "cache.week", "cache.settings"):
        assert key in bridge
    assert "reset: true" in bridge
    for command in ('"set_settings"', '"delete_recent"', '"delete_all"'):
        assert command in bridge
    today = read("renderer/pages/today.js")
    assert "strip.replaceChildren()" in today and "axis.replaceChildren()" in today
    timeline = read("renderer/pages/timeline.js")
    assert "if (!state.day)" in timeline and "rows.replaceChildren()" in timeline
    week = read("renderer/pages/week.js")
    assert "if (!w)" in week and "tiles.replaceChildren()" in week


def test_smoke_script_is_wired_and_uses_a_temp_profile() -> None:
    package = json.loads(read("package.json"))
    assert package["scripts"]["smoke"] == "node tools/smoke.mjs"
    smoke = read("tools/smoke.mjs")
    assert "FLAME_USER_DATA" in smoke
    assert "mkdtemp" in smoke and "rm(" in smoke
    assert "FLAME_PYTHON" in smoke
    assert "all 5 checks passed" in smoke
