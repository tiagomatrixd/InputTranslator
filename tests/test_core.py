import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

from src.config import DEFAULT_CONFIG, ConfigManager
from src.core.engines import EngineError
from src.core.hotkey import HotkeyError, HotkeyListener, parse_hotkey
from src.core.offline import OfflineEngine, OfflineUnavailable, _chunks, route
from src.core.offline_models import MODELS
from src.core.translator import TranslationFailed, TranslatorService


class Engine:
    def __init__(self, name, reply=None, error=None):
        self.name, self.reply, self.error, self.calls = name, reply, error, 0

    def translate(self, text, source, target):
        self.calls += 1
        if self.error:
            raise self.error
        return self.reply, "pt"


class Offline(Engine):
    ready = True

    def is_ready(self, s, t):
        return self.ready


def test_fallback_and_cooldown():
    bad, good = Engine("a", error=EngineError("HTTP 429", True)), Engine("b", "hi")
    s = TranslatorService([bad, good], Offline("Offline", "off"))
    assert s.translate("oi", "auto", "en").engine == "b"
    assert s.translate("olá", "auto", "en").engine == "b"
    assert bad.calls == 1, "motor limitado deve ser pulado"
    s.translate("oi", "auto", "en")
    assert good.calls == 2, "a repetição deve vir do cache"


def test_offline_when_all_fail():
    s = TranslatorService([Engine("a", error=OSError())], Offline("Offline", "off"))
    assert s.translate("oi", "pt", "en").engine == "Offline"


def test_failure_then_recovery_without_offline():
    e, off = Engine("a", "hi", OSError()), OfflineEngine(Path("nao-existe"))
    s = TranslatorService([e], off)
    with pytest.raises(TranslationFailed):
        s.translate("oi", "pt", "en")
    e.error = None
    assert s.translate("oi", "pt", "en").text == "hi", "deve tentar de novo mesmo em espera"


def test_offline_route():
    assert route("pt", "es") == [("pt", "en"), ("en", "es")]
    assert route("en", "zh-CN") == [("en", "zh")]
    assert route("es", "en") == [("es", "pt"), ("pt", "en")]
    assert route("es", "pt") == [("es", "pt")]


def test_low_disk_space_is_reported_before_download(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.disk_usage", lambda p: type("U", (), {"free": 1}))
    with pytest.raises(OfflineUnavailable, match="espaço"):
        OfflineEngine(tmp_path)._download(("pt", "en"), None, None)


def test_hotkey_parsing():
    assert parse_hotkey("Ctrl + Alt + T") == (3, 0x54)
    assert parse_hotkey("f9") == (0, 0x78)
    for bad in ("", "t", "shift+t", "alt", "alt+a+b", "alt+?"):
        with pytest.raises(HotkeyError):
            parse_hotkey(bad)


def test_failed_hotkey_keeps_previous(app):
    a, b = HotkeyListener(), HotkeyListener()
    a.register("ctrl+alt+shift+f22")
    b.register("ctrl+alt+shift+f23")
    # Mesma thread, ids iguais: use outro processo para ocupar o atalho.
    code = ("import ctypes,sys;u=ctypes.windll.user32;"
            "print(u.RegisterHotKey(None,9,7,0x87),flush=True);sys.stdin.read()")
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline().strip() == b"1"
        with pytest.raises(HotkeyError):
            a.register("ctrl+alt+shift+f24")
        assert a.current == "ctrl+alt+shift+f22"
    finally:
        p.communicate(b"")
        a.unregister()
        b.unregister()


@pytest.mark.parametrize("content", ["", "{quebrado", "[]", '{"hotkey": 5, "target_lang": "auto"}'])
def test_bad_config_uses_defaults(tmp_path, content):
    path = tmp_path / "config.json"
    path.write_text(content, encoding="utf-8")
    assert ConfigManager(path).data == DEFAULT_CONFIG


def test_config_roundtrip(tmp_path):
    ConfigManager(tmp_path / "c.json").set("target_lang", "es")
    assert json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))["target_lang"] == "es"
    assert [p.name for p in tmp_path.iterdir()] == ["c.json"]


HOLDER = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from PyQt6.QtCore import QCoreApplication
from src.core.single_instance import SingleInstance
app = QCoreApplication([])
s = SingleInstance("teste", Path(sys.argv[2]))
s.activated.connect(lambda: print("ativada", flush=True))
print(s.acquire(), flush=True)
if sys.argv[3] == "travada": time.sleep(60)
app.exec()
"""


@pytest.mark.parametrize("state", ["viva", "travada"])
def test_single_instance(app, tmp_path, state):
    from src.core.single_instance import SingleInstance
    root = str(Path(__file__).resolve().parent.parent)
    p = subprocess.Popen([sys.executable, "-c", HOLDER, root, str(tmp_path), state], stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline().strip() == b"True"
        second = SingleInstance("teste", tmp_path, timeout_ms=1500)
        if state == "viva":
            assert second.acquire() is False
            assert p.stdout.readline().strip() == b"ativada"
        else:
            assert second.acquire() is True, "deve assumir o lugar da instância congelada"
            assert p.wait(5) == 1
            second.release()
    finally:
        p.kill()


def test_no_network_goes_straight_to_offline():
    a, b = Engine("a", error=requests.ConnectionError()), Engine("b", "hi")
    assert TranslatorService([a, b], Offline("Offline", "off")).translate("oi", "pt", "en").engine == "Offline"
    assert b.calls == 0


def test_cancelled_request_stops_before_next_engine():
    e = Engine("a", "hi")
    with pytest.raises(TranslationFailed):
        TranslatorService([e], Offline("Offline", "off")).translate("oi", "pt", "en", lambda: True)
    assert e.calls == 0


def test_long_sentences_are_split_without_loss():
    tokens = ["▁a", "b", ","] * 40 + ["▁c", "d"] * 200
    parts = _chunks(tokens)
    assert sum(parts, []) == tokens
    assert all(len(p) <= 150 and p[0].startswith("▁") for p in parts)


def test_second_launch_waits_for_starting_instance(app, tmp_path):
    from src.core.single_instance import SingleInstance
    first, second = (SingleInstance("abrindo", tmp_path, timeout_ms=700) for _ in range(2))
    assert first._lock.tryLock(0)  # tem a trava, mas ainda não abriu o canal
    start = time.monotonic()
    assert second._ping() is False
    assert time.monotonic() - start >= 0.7
    first.release()


@pytest.mark.parametrize("payload", [b"adulterado", b"x" * 500_000])
def test_tampered_package_is_never_installed(tmp_path, monkeypatch, payload):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def raise_for_status(self): pass
        def iter_content(self, _size): return [payload]
    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    monkeypatch.setitem(MODELS, ("pt", "en"), ("https://x.invalid", "0" * 64, 10))
    engine = OfflineEngine(tmp_path)
    with pytest.raises(OfflineUnavailable, match="verificação"):
        engine.install("pt", "en")
    assert list(tmp_path.iterdir()) == []
