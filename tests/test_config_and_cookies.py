"""Offline tests for config handling and cookie-output validation.

All paths and subprocess results are synthetic; these tests never access the
network, invoke a real cookie-jar binary, or use real cookie data.
"""

import json
from types import SimpleNamespace
from unittest import mock

import pytest

from yt_dlp_plugins.postprocessor import cookie_master as cm


def test_load_config_returns_empty_dict_when_file_is_missing(tmp_path, monkeypatch):
    config_file = tmp_path / "config" / "cookie-master.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", config_file)

    assert cm._load_config() == {}


def test_load_config_reads_valid_json(tmp_path, monkeypatch):
    config_file = tmp_path / "cookie-master.json"
    config_file.write_text('{"profile_id": 42, "theme": "test"}', encoding="utf-8")
    monkeypatch.setattr(cm, "CONFIG_FILE", config_file)

    assert cm._load_config() == {"profile_id": 42, "theme": "test"}


def test_load_config_uses_empty_dict_for_corrupt_json(tmp_path, monkeypatch):
    config_file = tmp_path / "cookie-master.json"
    config_file.write_text("{not valid json", encoding="utf-8")
    monkeypatch.setattr(cm, "CONFIG_FILE", config_file)

    assert cm._load_config() == {}


def test_save_config_creates_parent_and_writes_formatted_json(tmp_path, monkeypatch):
    config_file = tmp_path / "nested" / "config" / "cookie-master.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", config_file)
    config = {"profile_id": 7, "enabled": True}

    cm._save_config(config)

    assert config_file.exists()
    assert json.loads(config_file.read_text(encoding="utf-8")) == config
    assert config_file.read_text(encoding="utf-8") == json.dumps(config, indent=2)


def test_fetch_cookies_returns_netscape_output_and_passes_password_via_env(monkeypatch):
    output = "# Netscape HTTP Cookie File\n# synthetic test data\n"
    completed = SimpleNamespace(returncode=0, stdout=output, stderr="")
    run = mock.Mock(return_value=completed)
    monkeypatch.setattr(cm.subprocess, "run", run)
    monkeypatch.setenv("COOKIE_MASTER_TEST_PARENT", "preserved")

    result = cm._fetch_cookies("/fake/cookie-jar", 12, "dummy-password")

    assert result == output.strip()
    run.assert_called_once()
    args, kwargs = run.call_args
    assert args[0] == ["/fake/cookie-jar", "use", "12"]
    assert kwargs["capture_output"] is True
    assert kwargs["text"] is True
    assert kwargs["env"]["COOKIE_JAR_PASSWORD"] == "dummy-password"
    assert kwargs["env"]["COOKIE_MASTER_TEST_PARENT"] == "preserved"
    assert "dummy-password" not in " ".join(args[0])


@pytest.mark.parametrize("stdout", ["", "not a cookie file", "Set-Cookie: fake=value"])
def test_fetch_cookies_rejects_invalid_output(monkeypatch, stdout):
    completed = SimpleNamespace(returncode=0, stdout=stdout, stderr="synthetic stderr")
    monkeypatch.setattr(cm.subprocess, "run", mock.Mock(return_value=completed))

    with pytest.raises(RuntimeError, match="does not look like a Netscape cookie file"):
        cm._fetch_cookies("/fake/cookie-jar", 3, "dummy-password")


def test_fetch_cookies_reports_stderr_when_command_fails(monkeypatch):
    completed = SimpleNamespace(
        returncode=2, stdout="", stderr="synthetic decryption failure\n"
    )
    run = mock.Mock(return_value=completed)
    monkeypatch.setattr(cm.subprocess, "run", run)

    with pytest.raises(RuntimeError, match="cookie-jar failed: synthetic decryption failure"):
        cm._fetch_cookies("/fake/cookie-jar", 3, "dummy-password")

    args, _ = run.call_args
    assert args[0] == ["/fake/cookie-jar", "use", "3"]
