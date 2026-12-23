"""Procura versões novas nas releases do GitHub, baixa e confere o instalador."""
import hashlib
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import requests
import win32con
import win32file
from PyQt6.QtCore import QObject, pyqtSignal

from src.config import LOCAL_DIR
from src.version import VERSION

log = logging.getLogger(__name__)

REPO = "tiagomatrixd/InputTranslator"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "InputTranslator-Setup.exe"
FOLDER = LOCAL_DIR / "updates"
_MAX_SIZE = 500 * 1024 * 1024


class UpdateError(RuntimeError):
    """Mensagem pronta para mostrar ao usuário."""


class UpdateCancelled(Exception):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    page: str
    url: str
    size: int
    sha256: str


def parse_version(text: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    if not match:
        raise ValueError(f"versão inválida: {text!r}")
    return tuple(int(n) for n in match.groups())


def find_update(current: str = VERSION) -> Release | None:
    """A release mais recente, se for mais nova que `current` e puder ser conferida."""
    r = requests.get(API_URL, timeout=(5, 10), headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    data = r.json()
    if parse_version(data["tag_name"]) <= parse_version(current):
        return None
    version = data["tag_name"].lstrip("v")
    prefix = f"https://github.com/{REPO}/releases/"
    for asset in data["assets"]:
        algorithm, _, digest = (asset.get("digest") or "").partition(":")
        if (asset["name"] == ASSET and algorithm == "sha256" and re.fullmatch(r"[0-9a-f]{64}", digest)
                and asset["browser_download_url"].startswith(prefix + "download/")
                and 0 < asset["size"] <= _MAX_SIZE):
            return Release(version, f"{prefix}tag/{data['tag_name']}",
                           asset["browser_download_url"], asset["size"], digest)
    log.warning("A versão %s não tem um instalador que possa ser conferido", version)
    return None


def download(release: Release, progress=lambda pct: None, cancelled=lambda: False,
             folder: Path = FOLDER) -> Path:
    """Baixa o instalador e devolve o caminho só se tamanho e SHA-256 conferirem."""
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < release.size * 6:  # instalador + arquivos instalados
        raise UpdateError(f"Pouco espaço em disco. Libere {release.size * 6 // 1_000_000} MB e tente de novo.")
    path = Path(tempfile.mkdtemp(dir=folder)) / ASSET
    verified = False
    try:
        done, digest = 0, hashlib.sha256()
        with requests.get(release.url, stream=True, timeout=(5, 30)) as r, open(path, "wb") as f:
            r.raise_for_status()
            for chunk in r.iter_content(256 * 1024):
                if cancelled():
                    raise UpdateCancelled
                done += len(chunk)
                if done > release.size:
                    break
                digest.update(chunk)
                f.write(chunk)
                progress(done * 100 // release.size)
        if done != release.size or digest.hexdigest() != release.sha256:
            log.error("Instalador da versão %s recusado: conteúdo diferente do esperado", release.version)
            raise UpdateError("O arquivo baixado não passou na verificação. Nada foi instalado.")
        verified = True
        return path
    finally:
        if not verified:
            shutil.rmtree(path.parent, ignore_errors=True)


def can_install() -> bool:
    return bool(getattr(sys, "frozen", False))


_locked = None  # mantém o instalador bloqueado enquanto o app estiver aberto


def _lock_and_verify(path: Path, sha256: str):
    """Impede que outro programa altere ou troque o arquivo e só então o confere."""
    handle = win32file.CreateFile(str(path), win32con.GENERIC_READ, win32con.FILE_SHARE_READ, None,
                                  win32con.OPEN_EXISTING, 0, None)
    digest = hashlib.sha256()
    while chunk := win32file.ReadFile(handle, 1024 * 1024)[1]:
        digest.update(chunk)
    if digest.hexdigest() != sha256:
        handle.Close()
        log.error("O instalador mudou depois do download; recusado")
        raise UpdateError("O instalador foi alterado depois do download. Nada foi instalado.")
    return handle


def install(path: Path, sha256: str):
    """Abre o instalador. É ele quem fecha o app, já com a permissão concedida:
    se ela for negada, a versão atual continua aberta."""
    global _locked
    _locked = _lock_and_verify(path, sha256)
    # Caminho real do arquivo conferido: uma junção de pasta no caminho original
    # poderia ser redirecionada para outro instalador.
    real = win32file.GetFinalPathNameByHandle(_locked, 0)
    real = "\\\\" + real[8:] if real.startswith("\\\\?\\UNC\\") else real.removeprefix("\\\\?\\")
    if os.path.abspath(real) != real:
        # Nomes como "pasta." mudam sem o prefixo "\\?\" e levariam a outro arquivo.
        _locked.Close()
        log.error("Caminho ambíguo para o instalador; recusado")
        raise UpdateError("Não foi possível abrir o instalador com segurança. Nada foi instalado.")
    log.info("Abrindo o instalador da atualização")
    os.startfile(real, arguments="/SILENT /SUPPRESSMSGBOXES /NORESTART")


def clean():
    shutil.rmtree(FOLDER, ignore_errors=True)


class Updater(QObject):
    """Faz a rede em segundo plano e responde por sinais."""
    found = pyqtSignal(object)      # Release
    up_to_date = pyqtSignal()
    check_failed = pyqtSignal()
    progress = pyqtSignal(int)
    ready = pyqtSignal(object)      # Path
    download_failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._checking = False
        self._cancel = None

    @property
    def downloading(self) -> bool:
        return self._cancel is not None

    def check(self):
        if not self._checking:
            self._checking = True
            threading.Thread(target=self._check, daemon=True, name="atualizacao").start()

    def _check(self):
        try:
            release = find_update()
        except Exception as e:
            log.warning("Não foi possível procurar atualizações: %s", type(e).__name__)
            self._checking = False
            self.check_failed.emit()
            return
        self._checking = False
        if release:
            self.found.emit(release)
        else:
            self.up_to_date.emit()

    def download(self, release: Release):
        if not self.downloading:
            self._cancel = threading.Event()
            threading.Thread(target=self._download, args=(release, self._cancel), daemon=True,
                             name="atualizacao").start()

    def cancel(self):
        if self._cancel:
            self._cancel.set()

    def _download(self, release, cancel):
        try:
            path = download(release, self.progress.emit, cancel.is_set)
        except UpdateCancelled:
            self._cancel = None
            self.cancelled.emit()
        except UpdateError as e:
            self._cancel = None
            self.download_failed.emit(str(e))
        except Exception as e:
            log.warning("Falha ao baixar a atualização: %s", type(e).__name__)
            self._cancel = None
            self.download_failed.emit("O download falhou. Verifique a internet e tente de novo.")
        else:
            self._cancel = None
            self.ready.emit(path)
