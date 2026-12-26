"""In-memory injection tests: stream cookiefile, no temp file, early timing.

All cookie data is dummy (example.com); no network, no real cookie-jar.
These pin yt-dlp's stream-cookiefile behaviour so an upstream change
fails loudly instead of silently reverting to unauthenticated downloads.
"""

import io
from types import SimpleNamespace
from unittest import mock

from yt_dlp import YoutubeDL
from yt_dlp.cookies import load_cookies

from yt_dlp_plugins.postprocessor import cookie_master as cm

DUMMY_COOKIES = (
    "# Netscape HTTP Cookie File\n"
    ".example.com\tTRUE\t/\tFALSE\t0\tdummy\tthrowaway\n"
)


def _patch_fetch(monkeypatch):
    monkeypatch.setattr(cm, "_load_config", lambda: {"profile_id": 1})
    monkeypatch.setattr(cm, "_find_binary", lambda: "/fake/cookie-jar")
    fetch = mock.Mock(return_value=DUMMY_COOKIES)
    monkeypatch.setattr(cm, "_fetch_cookies", fetch)
    monkeypatch.setenv("COOKIE_JAR_PASSWORD", "dummy-password")
    return fetch


def _fake_downloader(params=None):
    return SimpleNamespace(
        params=params if params is not None else {},
        _postprocessor_hooks=[],
        to_screen=lambda *a, **k: None,
        report_warning=lambda *a, **k: None,
        # PostProcessor.run is progress-hooked by yt-dlp's base class
        get_param=lambda name, default=None: default,
        evaluate_outtmpl=lambda tmpl, info: tmpl,
        to_console_title=lambda *a, **k: None,
    )


def test_injection_sets_stringio_cookiefile_and_writes_no_temp_file(
    tmp_path, monkeypatch
):
    fetch = _patch_fetch(monkeypatch)
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    downloader = _fake_downloader()

    cm.CookieMasterPP(downloader)

    fetch.assert_called_once()
    cookiefile = downloader.params["cookiefile"]
    assert isinstance(cookiefile, io.StringIO)
    jar = load_cookies(cookiefile, None, None)
    assert [(c.name, c.domain) for c in jar] == [("dummy", ".example.com")]
    assert list(tmp_path.iterdir()) == []


def test_injection_precedes_first_cookiejar_access(monkeypatch):
    _patch_fetch(monkeypatch)
    ydl = YoutubeDL({"quiet": True, "no_warnings": True})
    assert "cookiejar" not in ydl.__dict__  # not resolved yet

    cm.CookieMasterPP(ydl)

    assert isinstance(ydl.params["cookiefile"], io.StringIO)
    assert [(c.name, c.domain) for c in ydl.cookiejar] == [
        ("dummy", ".example.com")
    ]
    assert "dummy=throwaway" in ydl.cookiejar.get_cookie_header(
        "https://example.com/"
    )


def test_run_is_noop_and_does_not_fetch(monkeypatch):
    fetch = _patch_fetch(monkeypatch)
    pp = cm.CookieMasterPP(_fake_downloader())
    fetch.reset_mock()

    assert pp.run({"id": "x"}) == ([], {"id": "x"})
    fetch.assert_not_called()


def test_existing_cookie_config_is_not_clobbered(monkeypatch):
    fetch = _patch_fetch(monkeypatch)
    downloader = _fake_downloader({"cookiefile": "cookies.txt"})

    cm.CookieMasterPP(downloader)

    fetch.assert_not_called()
    assert downloader.params["cookiefile"] == "cookies.txt"
