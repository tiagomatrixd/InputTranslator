import os
import sys
import tempfile
from pathlib import Path

# Antes de importar o app: nada de tocar nas configurações reais.
_tmp = tempfile.mkdtemp(prefix="inputtranslator-tests-")
os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = _tmp
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def app():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def wait_for(app):
    def wait(condition, timeout=5000):
        for _ in range(timeout // 10):
            if condition():
                return True
            QTest.qWait(10)
        return bool(condition())
    return wait
