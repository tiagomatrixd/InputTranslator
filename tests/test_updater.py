import _winapi
import hashlib
import os
import re
import shutil
from pathlib import Path

import pytest
import requests

from src.core import updater
from src.core.updater import Release, UpdateCancelled, UpdateError, Updater, find_update, parse_version
from src.ui.update_dialog import UpdateDialog
from src.version import VERSION

DATA = b"instalador" * 1000
BASE = "https://github.com/tiagomatrixd/InputTranslator/releases/download/v9.0.0/"
RELEASE = Release("9.0.0", "https://github.com/x", BASE + updater.ASSET, len(DATA), hashlib.sha256(DATA).hexdigest())


class Response:
    def __init__(self, data=None, body=b""):
        self.data, self.body = data, body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        pass

    def json(self):
        return self.data

    def iter_content(self, _size):
        return [self.body[:100], self.body[100:]]


def api(tag="v9.0.0", **changes):
    asset = {"name": updater.ASSET, "size": len(DATA), "digest": "sha256:" + RELEASE.sha256,
             "browser_download_url": RELEASE.url, **changes}
    return Response({"tag_name": tag, "assets": [asset]})


def serve(monkeypatch, response):
    monkeypatch.setattr(requests, "get", lambda *a, **k: response)


def test_versions_match_and_compare():
    script = (Path(__file__).parent.parent / "installer.iss").read_text(encoding="utf-8-sig")
    assert re.search(r'MyAppVersion "(.+)"', script)[1] == VERSION
    assert parse_version("v2.10.0") > parse_version("2.9.9")


def test_finds_only_newer_and_verifiable_releases(monkeypatch):
    serve(monkeypatch, api())
    assert find_update("2.1.0").version == "9.0.0"
    assert find_update("9.0.0") is None and find_update("10.0.0") is None
    for bad in ({"digest": None}, {"digest": "md5:abc"}, {"name": "outro.exe"},
                {"browser_download_url": "https://exemplo.invalid/a.exe"}, {"size": 10**12}):
        serve(monkeypatch, api(**bad))
        assert find_update("2.1.0") is None, bad


def test_download_is_verified(monkeypatch, tmp_path):
    serve(monkeypatch, Response(body=DATA))
    assert updater.download(RELEASE, folder=tmp_path).read_bytes() == DATA
    for body in (DATA[:-1] + b"X", DATA[:-1], DATA + b"X"):
        folder = tmp_path / str(len(body)) / str(body[-1])
        serve(monkeypatch, Response(body=body))
        with pytest.raises(UpdateError):
            updater.download(RELEASE, folder=folder)
        assert list(folder.iterdir()) == []


def test_download_can_be_cancelled(monkeypatch, tmp_path):
    serve(monkeypatch, Response(body=DATA))
    with pytest.raises(UpdateCancelled):
        updater.download(RELEASE, cancelled=lambda: True, folder=tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def dialog(app, monkeypatch):
    opened = []
    monkeypatch.setattr(updater, "can_install", lambda: True)
    monkeypatch.setattr(updater, "install", lambda path, sha256: opened.append(path))
    d = UpdateDialog(Updater())
    d.offer(RELEASE)
    yield d, opened
    d.reject()


def test_installs_only_after_click(dialog, wait_for, monkeypatch):
    d, opened = dialog
    serve(monkeypatch, Response(body=DATA))
    assert opened == []
    d.action.click()
    assert wait_for(lambda: opened)
    assert opened[0].name == updater.ASSET and d.action.isEnabled()


def test_corrupted_update_is_not_opened(dialog, wait_for, monkeypatch):
    d, opened = dialog
    serve(monkeypatch, Response(body=b"falso"))
    d.action.click()
    assert wait_for(lambda: "verificação" in d.message.text())
    assert opened == [] and d.action.text() == "Tentar de novo"


def test_cancelled_dialog_never_installs(dialog, wait_for):
    d, opened = dialog
    d.reject()
    d._updater.ready.emit(Path("x"))
    assert opened == []


def test_installer_is_rechecked_and_locked_before_opening(monkeypatch, tmp_path):
    path, opened = tmp_path / updater.ASSET, []

    def launch(p, arguments):
        with pytest.raises(PermissionError):
            path.write_bytes(b"trocado")
        with pytest.raises(PermissionError):
            path.unlink()
        opened.append(p)

    monkeypatch.setattr(updater.os, "startfile", launch)
    path.write_bytes(b"trocado")
    with pytest.raises(UpdateError):
        updater.install(path, RELEASE.sha256)
    assert opened == []
    path.write_bytes(DATA)
    updater.install(path, RELEASE.sha256)
    assert [Path(p) for p in opened] == [path.resolve()]
    updater._locked.Close()


def test_redirected_folder_cannot_swap_installer(monkeypatch, tmp_path):
    real, fake, link = (tmp_path / n for n in ("real", "falso", "atalho"))
    for folder, content in ((real, DATA), (fake, b"falso")):
        folder.mkdir()
        (folder / updater.ASSET).write_bytes(content)
    _winapi.CreateJunction(str(real), str(link))
    opened = []

    def launch(p, arguments):
        link.rmdir()  # remove só a junção
        _winapi.CreateJunction(str(fake), str(link))
        with pytest.raises(PermissionError):
            real.rename(tmp_path / "outro")
        opened.append(Path(p).read_bytes())

    monkeypatch.setattr(updater.os, "startfile", launch)
    updater.install(link / updater.ASSET, RELEASE.sha256)
    assert opened == [DATA]
    updater._locked.Close()


def test_ambiguous_folder_name_is_refused(monkeypatch, tmp_path):
    dotted, fake = "\\\\?\\" + str(tmp_path / "real") + ".", tmp_path / "real"
    os.mkdir(dotted)
    fake.mkdir()
    try:
        with open(dotted + "\\" + updater.ASSET, "wb") as f:
            f.write(DATA)
        (fake / updater.ASSET).write_bytes(b"falso")
        opened = []
        monkeypatch.setattr(updater.os, "startfile", lambda p, arguments: opened.append(p))
        with pytest.raises(UpdateError):
            updater.install(Path(dotted + "\\" + updater.ASSET), RELEASE.sha256)
        assert opened == []
    finally:
        shutil.rmtree(dotted)
