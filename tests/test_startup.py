from scripts import autostart


def test_windows_login_registration(monkeypatch, tmp_path):
    monkeypatch.setattr(autostart.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    autostart.configure(True)
    files = list(tmp_path.rglob("*.vbs"))
    assert len(files) == 1
    assert "WScript.Shell" in files[0].read_text(encoding="utf-16")
    assert str(autostart.ROOT) in files[0].read_text(encoding="utf-16")
    autostart.configure(False)
    assert not files[0].exists()
