import json
import logging
import os
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "hotkey": "alt+t",
    "capture_hotkey": "alt+shift+t",
    "source_lang": "auto",
    "target_lang": "en",
    "reading_lang": "pt",  # idioma do texto capturado da tela
    "auto_send": True,
    "paste_delay_ms": 100,
    "start_with_windows": False,
    "check_updates": True,
    "window_width": 620,
}

SUPPORTED_LANGUAGES = {
    "auto": "Detectar idioma",
    "en": "Inglês",
    "pt": "Português",
    "es": "Espanhol",
    "fr": "Francês",
    "de": "Alemão",
    "it": "Italiano",
    "ru": "Russo",
    "ja": "Japonês",
    "ko": "Coreano",
    "zh-CN": "Chinês simplificado",
    "ar": "Árabe",
    "tr": "Turco",
    "nl": "Holandês",
    "pl": "Polonês",
    "uk": "Ucraniano",
    "hi": "Hindi",
    "id": "Indonésio",
}

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "InputTranslator"
# Os modelos offline são grandes: ficam fora do perfil que o Windows sincroniza.
LOCAL_DIR = Path(os.environ.get("LOCALAPPDATA", APP_DIR)) / "InputTranslator"


def _sanitize(data: dict) -> dict:
    """Mescla com os padrões, descartando valores de tipo ou idioma inválido."""
    merged = DEFAULT_CONFIG.copy()
    for key, default in DEFAULT_CONFIG.items():
        if key in data and type(data[key]) is type(default):
            merged[key] = data[key]
    if merged["source_lang"] not in SUPPORTED_LANGUAGES:
        merged["source_lang"] = DEFAULT_CONFIG["source_lang"]
    for key in ("target_lang", "reading_lang"):
        if merged[key] not in SUPPORTED_LANGUAGES or merged[key] == "auto":
            merged[key] = DEFAULT_CONFIG[key]
    for key in ("hotkey", "capture_hotkey"):
        if not merged[key].strip():
            merged[key] = DEFAULT_CONFIG[key]
    merged["paste_delay_ms"] = min(max(merged["paste_delay_ms"], 30), 1000)
    merged["window_width"] = min(max(merged["window_width"], 520), 1200)
    return merged


class ConfigManager:
    def __init__(self, path: Path | None = None):
        self.config_path = Path(path) if path else APP_DIR / "config.json"
        self.data = self.load()

    def load(self) -> dict:
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return _sanitize(data)
            log.warning("config.json em formato inesperado; usando os padrões")
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            log.exception("Não foi possível ler config.json; usando os padrões")
        return DEFAULT_CONFIG.copy()

    def save(self):
        """Grava em arquivo temporário e troca, para nunca deixar um JSON pela metade."""
        tmp = None
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.config_path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4, ensure_ascii=False)
            os.replace(tmp, self.config_path)
        except OSError:
            log.exception("Não foi possível salvar as configurações")
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)

    def get(self, key):
        return self.data.get(key, DEFAULT_CONFIG.get(key))

    def set(self, key, value):
        self.update({key: value})

    def update(self, values: dict):
        if any(self.data.get(k) != v for k, v in values.items()):
            self.data.update(values)
            self.save()


config = ConfigManager()
