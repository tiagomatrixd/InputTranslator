import pytest
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QImage
from PyQt6.QtTest import QTest

from src.core import ocr
from src.core.ocr import Line, join_lines
from src.core.translator import Translation, TranslationFailed
from src.ui.capture import ReadingPanel, ScreenSelector


class Service:
    fail = False

    def translate(self, text, source, target, cancelled=None):
        if self.fail:
            raise TranslationFailed
        return Translation(f"<{text}|{source}|{target}>", "en", "Google")


@pytest.fixture
def panel(app):
    p = ReadingPanel(Service())
    yield p
    p.dismiss()
    p.runner._pool.shutdown(wait=True)


def test_wrapped_lines_are_joined_and_items_kept():
    lines = [Line("The server went", 0, 0, 100, 10), Line("down.", 0, 13, 30, 23),
             Line("File", 0, 26, 20, 36), Line("Far away", 0, 90, 100, 100)]
    assert join_lines(lines) == "The server went down.\nFile\nFar away"


def test_reads_and_translates(panel, wait_for, monkeypatch):
    monkeypatch.setattr(ocr, "read_text", lambda image: "hello")
    panel.read(QImage(50, 20, QImage.Format.Format_RGB32), QRect(0, 0, 50, 20))
    assert wait_for(lambda: panel.bubble.isVisible())
    assert panel.bubble.toPlainText() == "<hello|auto|pt>"


@pytest.mark.parametrize("result, message", [("", "Nenhum texto"), (OSError(), "ler essa área")])
def test_reading_problems_are_explained(panel, wait_for, monkeypatch, result, message):
    def read(_image):
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(ocr, "read_text", read)
    panel.read(QImage(50, 20, QImage.Format.Format_RGB32), QRect(0, 0, 50, 20))
    assert wait_for(lambda: message in panel.status.text())
    assert not panel.bubble.isVisible()


def test_translation_failure_can_be_retried(panel, wait_for, monkeypatch):
    monkeypatch.setattr(ocr, "read_text", lambda image: "hello")
    panel.runner.service.fail = True
    panel.read(QImage(50, 20, QImage.Format.Format_RGB32), QRect(0, 0, 50, 20))
    assert wait_for(lambda: panel.retry.isVisible())
    panel.runner.service.fail = False
    panel.retry.click()
    assert wait_for(lambda: panel.bubble.isVisible())


def test_selection_by_dragging_and_escape(app):
    s, got = ScreenSelector(), []
    s.selected.connect(lambda image, area: got.append((image.width(), area)))
    s.start()
    cover = s._covers[0]
    QTest.mouseClick(cover, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert s.active and not got, "um clique sem arrastar não captura"
    QTest.mousePress(cover, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    QTest.mouseMove(cover, QPoint(110, 60))
    QTest.mouseRelease(cover, Qt.MouseButton.LeftButton, pos=QPoint(110, 60))
    assert len(got) == 1 and got[0][0] >= 100 and not s.active
    s.start()
    QTest.keyClick(s._covers[0], Qt.Key.Key_Escape)
    assert not s.active
