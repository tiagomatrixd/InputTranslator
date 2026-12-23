"""Cadeia de motores com alternativa automática e execução fora da interface."""
import logging
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import requests
from PyQt6.QtCore import QObject, pyqtSignal

from src.core.engines import EngineError, GoogleEngine, MicrosoftEngine
from src.core.offline import OfflineEngine, OfflineUnavailable

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Translation:
    text: str
    detected: str
    engine: str
    guessed: bool = False  # origem suposta, sem detecção


class TranslationFailed(RuntimeError):
    pass


class TranslatorService:
    CACHE_SIZE = 300
    COOLDOWN = 30          # motor com falha é pulado por este tempo (s)
    RATE_LIMIT_COOLDOWN = 300

    def __init__(self, engines=None, offline=None):
        self.engines = engines if engines is not None else [
            GoogleEngine(), GoogleEngine("clients5.google.com", "dict-chrome-ex"), MicrosoftEngine(),
        ]
        self.offline = offline or OfflineEngine()
        self._cache = OrderedDict()
        self._blocked = {}
        self._last_detected = None
        self._lock = threading.Lock()

    def translate(self, text: str, source: str, target: str,
                  cancelled=lambda: False) -> Translation:
        text = text.strip()
        if not text or source == target:
            return Translation(text, source, "")
        key = (text, source, target)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]

        now = time.monotonic()
        available = [e for e in self.engines if self._blocked.get(id(e), 0) <= now]
        offline_source = self._offline_source(source, target)
        has_offline = self.offline.is_ready(offline_source, target)
        # Todos em espera e sem pacote offline: melhor tentar do que recusar.
        for engine in available or ([] if has_offline else self.engines):
            if cancelled():
                raise TranslationFailed("Pedido substituído")
            try:
                translated, detected = engine.translate(text, source, target)
                if not translated:
                    raise EngineError("resposta vazia")
            except Exception as e:
                limited = getattr(e, "rate_limited", False)
                self._blocked[id(engine)] = time.monotonic() + (
                    self.RATE_LIMIT_COOLDOWN if limited else self.COOLDOWN)
                # Só o tipo: mensagens do requests incluem a URL.
                log.warning("%s falhou: %s", engine.name, e if isinstance(e, EngineError) else type(e).__name__)
                if has_offline and isinstance(e, requests.ConnectionError):
                    # Sem rede, os outros também falhariam: vai direto ao pacote local.
                    self._blocked.update((id(x), time.monotonic() + self.COOLDOWN) for x in self.engines)
                    break
                continue
            self._blocked.pop(id(engine), None)
            result = Translation(translated, detected, engine.name)
            with self._lock:
                self._last_detected = detected
                self._cache[key] = result
                if len(self._cache) > self.CACHE_SIZE:
                    self._cache.popitem(last=False)
            return result

        try:
            translated, detected = self.offline.translate(text, offline_source, target)
            return Translation(translated, detected, self.offline.name, guessed=source == "auto")
        except OfflineUnavailable:
            pass
        except Exception:
            log.exception("O motor offline falhou")
        raise TranslationFailed("Nenhum serviço de tradução respondeu")

    def _offline_source(self, source, target):
        """O modelo local não detecta idioma: usa o último detectado."""
        if source != "auto":
            return source
        if self._last_detected and self._last_detected != target:
            return self._last_detected
        return "en" if target == "pt" else "pt"


class TranslationRunner(QObject):
    """Executa traduções em segundo plano; só o último pedido gera resposta.

    Pedidos antigos são ignorados, nunca interrompidos à força: matar uma thread
    Python pode congelar o processo inteiro.
    """
    succeeded = pyqtSignal(object)  # Translation
    failed = pyqtSignal()
    _done = pyqtSignal(int, object)

    def __init__(self, service: TranslatorService, parent=None):
        super().__init__(parent)
        self.service = service
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="traducao")
        self._current = 0
        self._future = None
        self._done.connect(self._on_done)

    def request(self, text, source, target):
        self.cancel()
        self._future = self._pool.submit(self._work, self._current, text, source, target)

    def cancel(self):
        self._current += 1
        if self._future:
            self._future.cancel()

    def _work(self, request_id, text, source, target):
        def cancelled():
            return request_id != self._current

        try:
            result = self.service.translate(text, source, target, cancelled)
        except TranslationFailed:
            result = None
        except Exception:
            log.exception("Erro inesperado na tradução")
            result = None
        try:
            self._done.emit(request_id, result)
        except RuntimeError:
            pass  # o app está fechando

    def _on_done(self, request_id, result):
        if request_id != self._current:
            return
        if result is None:
            self.failed.emit()
        else:
            self.succeeded.emit(result)
