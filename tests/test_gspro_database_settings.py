"""Database choices are read-only, validated, and persisted only on apply."""

import queue
import sqlite3
from contextlib import closing

import pytest

from src.connections.controller import SourceConnections, StudioConnectionSetup
from src.gspro import settings
from src.ui import gspro_database_dialog as picker


def make_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE DrivingRangeShot (ID INTEGER, DateCreated TEXT, ShotData TEXT)")
        db.commit()
    return path


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("SPS_SHOT_SOURCE_FILE", str(tmp_path / "settings.json"))
    monkeypatch.delenv("SPS_GSPRO_DB", raising=False)
    monkeypatch.delenv("SPS_SHOT_SOURCE", raising=False)
    settings.save_settings(source="gspro")
    connections = SourceConnections(queue.Queue())
    return StudioConnectionSetup(connections, settings), connections


def test_custom_empty_database_restarts_reader_and_survives_reload(tmp_path, setup):
    controller, connections = setup
    path = make_db(tmp_path / "Bay #2 100%" / "GSPro.db")
    original = path.read_bytes()
    picker.apply_database_choice(controller, connections.active_for, str(path))
    assert settings.load_settings(refresh=True)["db_path"] == str(path)
    assert connections.active_for("gspro")
    assert path.read_bytes() == original
    generation = connections.input_queue("gspro").generation
    picker.apply_database_choice(controller, connections.active_for, str(path))
    assert connections.input_queue("gspro").generation == generation


def test_template_and_non_database_leave_reader_and_preference_intact(tmp_path, setup):
    controller, connections = setup
    correct = make_db(tmp_path / "Good" / "GSPro.db")
    picker.apply_database_choice(controller, connections.active_for, str(correct))
    generation = connections.input_queue("gspro").generation
    template = make_db(tmp_path / "StreamingAssets" / "DefaultDatabase" / "GSPro.db")
    wrong = tmp_path / "invalid.db"
    wrong.write_text("not SQLite")
    for candidate, error in ((template, "installation template"), (wrong, "could not read")):
        with pytest.raises(ValueError, match=error):
            picker.apply_database_choice(controller, connections.active_for, str(candidate))
    assert settings.effective_db_path() == str(correct)
    assert connections.input_queue("gspro").generation == generation


def test_auto_clears_manual_override(tmp_path, setup, monkeypatch):
    controller, connections = setup
    correct = make_db(tmp_path / "Auto" / "GSPro.db")
    custom = make_db(tmp_path / "Custom" / "GSPro.db")
    monkeypatch.setattr(picker, "locate_gspro_database_path", lambda: str(correct))
    picker.apply_database_choice(controller, connections.active_for, str(custom))
    picker.apply_database_choice(controller, connections.active_for, "")
    assert settings.load_settings(refresh=True)["db_path"] == ""
    assert connections.active_for("gspro")


def test_environment_override_cannot_be_changed(tmp_path, setup, monkeypatch):
    controller, connections = setup
    custom = make_db(tmp_path / "Custom" / "GSPro.db")
    monkeypatch.setenv("SPS_GSPRO_DB", str(custom))
    with pytest.raises(ValueError, match="SPS_GSPRO_DB"):
        picker.apply_database_choice(controller, connections.active_for, "")
    assert not connections.active_for("gspro")
