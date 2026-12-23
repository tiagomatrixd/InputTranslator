import time

import pytest

from src.core.injector import TextInjector
from src.core.translator import Translation, TranslationFailed
from src.ui.overlay import TranslatorOverlay


class Service:
    delay, fail, guessed = 0.0, False, False

    def __init__(self):
        self.calls = []

    def translate(self, text, source, target, cancelled=None):
        self.calls.append((text, source, target))
        time.sleep(self.delay)
        if self.fail:
            raise TranslationFailed
        return Translation(f"<{text}|{target}>", "pt", "Offline" if self.guessed else "Google", self.guessed)


@pytest.fixture
def setup(app, monkeypatch):
    sent = []
    monkeypatch.setattr(TextInjector, "set_clipboard_text", staticmethod(lambda t: None))
    monkeypatch.setattr(TextInjector, "get_paste_target", classmethod(lambda cls: 0))
    monkeypatch.setattr(TextInjector, "focus", staticmethod(lambda h: True))
    service = Service()
    o = TranslatorOverlay(service)
    monkeypatch.setattr(TextInjector, "paste_into", classmethod(
        lambda cls, h, auto, delay, done: sent.append(o._result.text)))
    o.show_overlay(1)
    yield o, service, sent
    o.hide_overlay()
    o.runner._pool.shutdown(wait=True)


def test_rapid_swaps_do_not_freeze(setup, wait_for):
    """Regressão: na v1, inverter idiomas matava threads vivas e congelava o app."""
    o, service, _ = setup
    service.delay = 0.05
    for i in range(100):
        o.input.setPlainText(f"texto {i}")
        o._translate()
        o._swap_languages()
        o._translate()
    expected = f"<texto 99|{o.target_combo.currentData()}>"
    assert wait_for(lambda: o._result and o._result.text == expected)


def test_enter_waits_for_current_text(setup, wait_for):
    """Regressão: Enter logo após editar enviava a tradução do texto antigo."""
    o, service, sent = setup
    o.input.setPlainText("antigo")
    assert wait_for(lambda: o._result)
    service.delay = 0.1
    o.input.setPlainText("novo")
    o.send()
    assert sent == []
    assert wait_for(lambda: sent)
    assert sent == [f"<novo|{o.target_combo.currentData()}>"]


def test_failure_never_sends_original(setup, wait_for):
    """Regressão: sem internet, o texto sem tradução era enviado."""
    o, service, sent = setup
    service.fail = True
    o.input.setPlainText("segredo")
    o.send()
    assert wait_for(lambda: o.retry_btn.isVisible())
    assert sent == [] and o.isVisible() and o.input.toPlainText() == "segredo"
    service.fail = False
    o.retry_btn.click()
    assert wait_for(lambda: o._result)
    assert sent == []


def test_swap_makes_one_request(setup, wait_for):
    o, service, _ = setup
    o.input.setPlainText("oi")
    assert wait_for(lambda: o._result)
    service.calls.clear()
    o._swap_languages()
    assert wait_for(lambda: not o._pending_key and service.calls)
    assert len(service.calls) == 1


def test_reopening_resumes_cancelled_translation(setup, wait_for):
    o, service, _ = setup
    o.input.setPlainText("oi")
    o.hide_overlay()
    o.present()
    assert wait_for(lambda: o._result)


def test_guessed_language_needs_second_enter(setup, wait_for):
    o, service, sent = setup
    service.guessed = True
    o.input.setPlainText("oi")
    o.send()
    assert wait_for(lambda: o._result)
    assert sent == [] and o.isVisible()
    o.send()
    assert len(sent) == 1


def test_target_follows_focused_window(setup, wait_for, monkeypatch):
    o, _, _ = setup
    monkeypatch.setattr(TextInjector, "get_paste_target", classmethod(lambda cls: 42))
    assert wait_for(lambda: o.target_hwnd == 42)


def test_queued_send_keeps_window_from_enter(setup, wait_for, monkeypatch):
    """Trocar de janela enquanto a tradução carrega não pode mudar o destino."""
    o, service, sent = setup
    focused = []
    monkeypatch.setattr(TextInjector, "focus", staticmethod(lambda h: focused.append(h) or True))
    service.delay = 0.5
    o.input.setPlainText("oi")
    o.send()
    monkeypatch.setattr(TextInjector, "get_paste_target", classmethod(lambda cls: 99))
    assert wait_for(lambda: sent)
    assert focused == [1]
