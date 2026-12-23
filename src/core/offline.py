"""Tradução local com CTranslate2 e os modelos abertos do projeto Argos Translate."""
import logging
import re
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path

import requests

from src.config import LOCAL_DIR

log = logging.getLogger(__name__)

INDEX_URL = "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"
_CODES = {"zh-CN": "zh"}
# config.json é opcional: modelos mais antigos não o incluem.
_MODEL_FILES = ("sentencepiece.model", "model/model.bin")
# Só existem no formato BPE, que não é suportado aqui.
_UNSUPPORTED = {("es", "en"), ("uk", "en"), ("id", "en"), ("en", "pl"), ("en", "id")}
_SPACE_NEEDED = 250 * 1024 * 1024  # compactado + extraído, com folga
_MAX_TOKENS = 150  # acima disso o modelo corta o resultado
_SENTENCES = re.compile(r"(?<=[.!?…])\s+|(?<=[。！？])")


class OfflineUnavailable(RuntimeError):
    pass


class DownloadCancelled(Exception):
    pass


def _code(lang: str) -> str:
    return _CODES.get(lang, lang)


def route(source: str, target: str) -> list[tuple[str, str]]:
    """Os modelos passam pelo inglês: pt->es vira pt->en e en->es.
    O espanhol de origem passa pelo português, pois o es->en não é compatível."""
    s, t = _code(source), _code(target)
    if s == t:
        return []
    if s == "es":
        return [("es", "pt")] + route("pt", t)
    return [(s, t)] if "en" in (s, t) else [(s, "en"), ("en", t)]


def _chunks(tokens: list[str]) -> list[list[str]]:
    """Divide frases longas, de preferência após vírgula e nunca no meio de uma palavra."""
    parts = []
    while len(tokens) > _MAX_TOKENS:
        window = range(_MAX_TOKENS, _MAX_TOKENS // 2, -1)
        cut = next((i for i in window if tokens[i - 1].endswith((",", ";", ":"))), None) \
            or next((i for i in window if tokens[i].startswith("▁")), _MAX_TOKENS)
        parts.append(tokens[:cut])
        tokens = tokens[cut:]
    return parts + [tokens]


class OfflineEngine:
    name = "Offline"

    def __init__(self, folder: Path = LOCAL_DIR / "models"):
        self.folder = Path(folder)
        self._loaded = {}
        self._lock = threading.Lock()

    def _path(self, pair) -> Path:
        return self.folder / f"{pair[0]}_{pair[1]}"

    def missing(self, source: str, target: str) -> list[tuple[str, str]]:
        return [p for p in route(source, target) if not (self._path(p) / "model" / "model.bin").exists()]

    def is_supported(self, source: str, target: str) -> bool:
        return not _UNSUPPORTED & set(route(source, target))

    def is_ready(self, source: str, target: str) -> bool:
        return not self.missing(source, target)

    def translate(self, text, source, target):
        if self.missing(source, target):
            raise OfflineUnavailable("pacote offline não instalado")
        for pair in route(source, target):
            text = self._run(pair, text)
        return text, source

    def _load(self, pair):
        with self._lock:
            if pair not in self._loaded:
                import ctranslate2
                import sentencepiece
                path = self._path(pair)
                self._loaded[pair] = (
                    ctranslate2.Translator(str(path / "model"), device="cpu", compute_type="int8", intra_threads=4),
                    # Pelos bytes: o carregador nativo falha com acentos no caminho.
                    sentencepiece.SentencePieceProcessor(model_proto=(path / "sentencepiece.model").read_bytes()),
                )
            return self._loaded[pair]

    def _run(self, pair, text):
        translator, sp = self._load(pair)
        lines = [[s for s in _SENTENCES.split(line) if s.strip()] for line in text.split("\n")]
        lines = [[c for s in line for c in _chunks(sp.encode(s, out_type=str))] for line in lines]
        batch = [c for line in lines for c in line]
        if not batch:
            return text
        # Uma frase por vez: juntas, o modelo descarta parte do texto.
        results = iter(translator.translate_batch(batch, beam_size=4, replace_unknowns=True, max_batch_size=16,
                                                 max_decoding_length=_MAX_TOKENS * 3))
        return "\n".join(
            " ".join("".join(next(results).hypotheses[0]).replace("▁", " ").strip() for _ in line)
            for line in lines
        )

    def install(self, source: str, target: str, progress=lambda pct: None, cancelled=lambda: False):
        """Baixa os modelos que faltam (cerca de 65 MB cada)."""
        missing = self.missing(source, target)
        if not missing:
            return
        if not self.is_supported(source, target):
            raise OfflineUnavailable("Não há pacote offline para esse par de idiomas.")
        r = requests.get(INDEX_URL, timeout=15)
        r.raise_for_status()
        links = {(p["from_code"], p["to_code"]): p["links"] for p in r.json()}
        for pair in missing:
            if pair not in links:
                raise OfflineUnavailable("Não há pacote offline para esse par de idiomas.")
        for i, pair in enumerate(missing):
            url = next((u for u in links[pair] if u.startswith("https://")), None)
            if not url:
                raise OfflineUnavailable("Não há pacote offline para esse par de idiomas.")
            self._download(url, pair, lambda f, i=i: progress(int((i + f) * 100 / len(missing))), cancelled)

    def _download(self, url, pair, progress, cancelled):
        self.folder.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.folder).free < _SPACE_NEEDED:
            raise OfflineUnavailable("Pouco espaço em disco. Libere pelo menos 250 MB e tente de novo.")
        with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
            archive = Path(tmp) / "model.zip"
            with requests.get(url, stream=True, timeout=(5, 30)) as r, open(archive, "wb") as f:
                r.raise_for_status()
                total, done = int(r.headers.get("Content-Length", 0)), 0
                for chunk in r.iter_content(256 * 1024):
                    if cancelled():
                        raise DownloadCancelled
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        progress(min(done / total, 1))
            staging = Path(tmp) / "out"
            with zipfile.ZipFile(archive) as z:
                # Extrai só os arquivos conhecidos, com destino fixo.
                for name in z.namelist():
                    relative = name.partition("/")[2]
                    if relative in (*_MODEL_FILES, "model/config.json") or re.fullmatch(r"model/\w*vocabulary\.(json|txt)", relative):
                        target = staging / relative
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(name) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
            if not all((staging / f).exists() for f in _MODEL_FILES):
                raise OfflineUnavailable("O pacote baixado está incompleto.")
            final = self._path(pair)
            if final.exists():
                shutil.rmtree(final)
            staging.rename(final)
        log.info("Pacote offline instalado: %s_%s", *pair)
