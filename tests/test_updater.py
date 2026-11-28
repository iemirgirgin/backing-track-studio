import inspect
import io
import json
import urllib.error
import urllib.request

import bts.updater as updater


class _FakeResp:
    def __init__(self, payload: dict) -> None:
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_check_latest_newer_same_and_error(monkeypatch):
    # Newer release
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5: _FakeResp(
            {
                "tag_name": "v0.3.0",
                "html_url": "https://github.com/acme/bts/releases/tag/v0.3.0",
                "body": "Notes",
            }
        ),
    )
    info = updater.check_latest("acme/bts", "0.2.0")
    assert info is not None
    assert info.version == "0.3.0"
    assert info.html_url.endswith("v0.3.0")
    assert info.body == "Notes"

    # Same version -> None
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5: _FakeResp(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/acme/bts/releases/tag/v0.2.0",
                "body": "",
            }
        ),
    )
    assert updater.check_latest("acme/bts", "0.2.0") is None

    # Network error -> None
    def _raise(*args, **kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", _raise)
    assert updater.check_latest("acme/bts", "0.2.0") is None


def test_updater_contains_no_download_or_exec_primitives():
    src = inspect.getsource(updater)
    assert "urlretrieve" not in src
    assert "subprocess" not in src
    assert "open(" not in src or "urlopen(" in src and src.replace("urlopen(", "")
    assert "open(" not in src.replace("urlopen(", "")
