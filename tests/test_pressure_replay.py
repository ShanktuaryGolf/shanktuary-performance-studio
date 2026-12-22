from types import SimpleNamespace

import pytest

from src.processing.pressure.replay import PressureReplay


def trace():
    return [
        dict(rel_time_s=-1.0 + i / 20, total_kg=20 + i, cop_x=i,
             pct_left=30 + i / 2, pct_right=70 - i / 2, force_bw=(20 + i) / 75)
        for i in range(81)
    ]


def test_replay_timing_and_speed():
    frames = [{"rel_time_s": t} for t in (-1, -0.9, -0.6, 1.0)]
    player = PressureReplay(frames)
    assert player.duration == 2.0
    player.toggle(10)
    player.tick(10.2)
    assert player.index == 1
    player.change_speed(0.5, 10.2)
    player.tick(10.8)
    assert player.index == 2
    player.toggle(11)
    at = player.position
    player.tick(50)
    assert player.position == at
    player.seek(1.9)
    player.change_speed(0.25, 51)
    player.toggle(52)
    player.tick(53)
    assert not player.playing and player.index == 3
    player.toggle(54)
    assert player.playing and player.index == 0
    assert [f["rel_time_s"] for f in frames] == [-1, -0.9, -0.6, 1.0]


def test_replay_legacy_and_invalid_timing():
    assert PressureReplay([{"timestamp": 20}, {"timestamp": 21.5}]).duration == 1.5
    for frames in ([], [{}], [{}, {}], [{"rel_time_s": 0}, {"rel_time_s": float("nan")}],
                   [{"rel_time_s": 2}, {"rel_time_s": 1}]):
        replay = PressureReplay(frames)
        replay.toggle(1)
        assert not replay.playing


def test_desktop_replays_disk_trace_with_live_boards_present(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("SPS_UI_PREVIEW", "1")
    monkeypatch.setenv("SPS_SHOT_SOURCE_FILE", str(tmp_path / "source.json"))
    import shanktuary_performance_studio as studio
    from src.ui import ShanktuaryDesktopApp

    monkeypatch.setattr(studio, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(studio, "get_data_dir", lambda: tmp_path)
    monkeypatch.setattr(studio, "legacy_data_dirs", lambda: [])
    monkeypatch.setattr(studio, "SESSION_LOG_PATH", str(tmp_path / "history.json"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    try:
        root.geometry("1177x818")
        app = ShanktuaryDesktopApp(root)
        root.update()
        frames = trace()
        shot = dict(shotId="synthetic-replay", club="7 Iron", has_pressure_trace=True)
        app.get_active_session()["shots"] = [shot]
        app.current_shot = shot
        app.selected_shot_index = 0
        path = app.trace_store.save(shot["shotId"], frames)
        assert path
        live = dict(total_kg=99.0, pct_left=20, pct_right=80)
        monkeypatch.setattr(studio.obs_server, "pressure_manager",
                            SimpleNamespace(latest_frame=live, is_simulator=False))
        app.set_mode(8)
        assert app.lab_replay is None
        (x1, y1, x2, y2), action = app.lab_replay_controls[0]
        assert action == "play"
        app.handle_mouse_press(SimpleNamespace(x=(x1+x2)/2, y=(y1+y2)/2))
        assert app.lab_replay and app.lab_replay.playing
        assert app.pressure_display_trail() == (tuple(frames), True)
        left, top, right, bottom = app.lab_replay_scrub_rect
        app.handle_mouse_press(SimpleNamespace(x=(left+right)/2, y=(top+bottom)/2))
        assert not app.lab_replay.playing
        assert app.lab_replay.index == 40
        rendered = {app.canvas.itemcget(i, "text") for i in app.canvas.find_all()
                    if app.canvas.type(i) == "text"}
        assert "60.0" in rendered and "99.0" not in rendered
        assert "Replay  2.0 / 4.0 s" in rendered
        app.handle_mouse_release(None)
        assert not app.lab_replay_dragging
        app.handle_key_press(SimpleNamespace(keysym="s"))
        assert app.lab_replay.speed == 0.5
        app.handle_key_press(SimpleNamespace(keysym="Escape"))
        assert app.lab_replay is None and root.winfo_exists()
        assert app.trace_store.load(shot["shotId"]) == frames
    finally:
        root.destroy()
