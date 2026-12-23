"""Motores de tradução online. Cada um recebe (texto, origem, destino) e devolve
(tradução, idioma detectado), ou lança uma exceção."""
import re
import threading
import time

import requests

TIMEOUT = (3, 5)  # conexão, leitura
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class EngineError(RuntimeError):
    def __init__(self, message: str, rate_limited: bool = False):
        super().__init__(message)
        self.rate_limited = rate_limited


def _check(response: requests.Response):
    if response.status_code != 200:
        # Sem a URL: ela contém o texto do usuário e iria parar no log.
        raise EngineError(f"HTTP {response.status_code}", response.status_code in (403, 429))


class GoogleEngine:
    name = "Google"

    def __init__(self, host: str = "translate.googleapis.com", client: str = "gtx"):
        self._url = f"https://{host}/translate_a/single"
        self._client = client

    def translate(self, text, source, target):
        # POST: a URL do GET estoura com textos longos.
        r = requests.post(
            self._url,
            params={"client": self._client, "sl": source, "tl": target, "dt": "t"},
            data={"q": text}, headers={"User-Agent": _UA}, timeout=TIMEOUT,
        )
        _check(r)
        data = r.json()
        translated = "".join(seg[0] for seg in data[0] or [] if seg and seg[0])
        return translated, (data[2] if len(data) > 2 and data[2] else source)


class MicrosoftEngine:
    """Tradutor do Bing. A página fornece uma credencial temporária."""
    name = "Microsoft"
    _LANGS = {"auto": "auto-detect", "zh-CN": "zh-Hans"}

    def __init__(self):
        self._lock = threading.Lock()
        self._auth = None
        self._expires = 0.0

    def _login(self):
        with self._lock:
            if self._auth and time.monotonic() < self._expires:
                return self._auth
            session = requests.Session()
            session.headers["User-Agent"] = _UA
            page = session.get("https://www.bing.com/translator", timeout=TIMEOUT)
            _check(page)
            ig = re.search(r'IG:"([^"]+)"', page.text)
            iid = re.search(r'data-iid="(translator[^"]+)"', page.text)
            token = re.search(r"params_AbusePreventionHelper\s*=\s*\[(\d+),\s*\"([^\"]+)\",\s*(\d+)", page.text)
            if not (ig and iid and token):
                raise EngineError("credencial não encontrada")
            host = page.url.split("/translator")[0]  # o Bing redireciona por região
            self._auth = (session, host, ig[1], iid[1], token[1], token[2])
            self._expires = time.monotonic() + min(int(token[3]) / 1000, 3600) * 0.8
            return self._auth

    def translate(self, text, source, target):
        if len(text) > 1000:
            raise EngineError("texto longo demais")
        session, host, ig, iid, key, token = self._login()
        r = session.post(
            f"{host}/ttranslatev3", params={"isVertical": "1", "IG": ig, "IID": iid},
            data={
                "fromLang": self._LANGS.get(source, source), "to": self._LANGS.get(target, target),
                "text": text, "token": token, "key": key,
            },
            timeout=TIMEOUT,
        )
        try:
            _check(r)
            item = r.json()[0]
            detected = item.get("detectedLanguage", {}).get("language", source)
            return item["translations"][0]["text"], {"zh-Hans": "zh-CN"}.get(detected, detected)
        except (EngineError, LookupError, TypeError, ValueError):
            self._auth = None  # credencial rejeitada: renova na próxima tentativa
            raise
