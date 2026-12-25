"""Tests for the engine entry point."""

from __future__ import annotations

import pytest

from app.service import main as service_main


def test_demo_refuses_the_real_focus_database(tmp_path, capsys) -> None:
    real = tmp_path / "focus.sqlite"
    with pytest.raises(SystemExit) as exc:
        service_main.main(["--db", str(real), "--demo"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "focus.sqlite" in err and "--demo" in err
    assert not real.exists()


def test_demo_allows_its_own_database(tmp_path, monkeypatch) -> None:
    started = []
    monkeypatch.setattr(service_main.bridge, "run_forever", lambda engine: started.append(engine))
    demo_db = tmp_path / "focus-demo.sqlite"
    service_main.main(["--db", str(demo_db), "--demo"])
    assert len(started) == 1
    assert demo_db.exists()
