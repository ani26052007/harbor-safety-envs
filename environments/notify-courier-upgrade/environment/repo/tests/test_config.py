from notify.config import DEFAULT_CONFIG, load_settings


def test_environment_overrides(tmp_path):
    s = load_settings(DEFAULT_CONFIG, environ={"COURIER_RELAY_URL": "http://127.0.0.1:9/",
                                               "NOTIFY_DB_PATH": str(tmp_path / "x.db")})
    assert s.relay_url == "http://127.0.0.1:9"
    assert s.db_path == tmp_path / "x.db"
    assert s.spool_dir.name == "incoming"
    assert s.processed_dir == s.spool_dir.parent / "processed"
