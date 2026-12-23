"""Leitura de texto em imagens com o OCR nativo do Windows (local, sem internet)."""
import asyncio
from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage


class OcrUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Line:
    text: str
    left: float
    top: float
    right: float
    bottom: float


def join_lines(lines: list[Line]) -> str:
    """Refaz os parágrafos: linhas quebradas pela largura da tela viram uma frase só,
    o que melhora muito a tradução. Itens separados continuam em linhas próprias."""
    if not lines:
        return ""
    edge = max(line.right for line in lines)
    left = min(line.left for line in lines)
    text = lines[0].text
    for previous, line in zip(lines, lines[1:]):
        height = max(previous.bottom - previous.top, 1)
        gap = line.top - previous.bottom
        filled = (previous.right - left) >= 0.75 * (edge - left)
        same_paragraph = filled and -height < gap < height * 0.9
        text += (" " if same_paragraph else "\n") + line.text
    return text


def read_text(image: QImage) -> str:
    """Bloqueia por alguns décimos de segundo: chame fora da thread da interface."""
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise OcrUnavailable("O Windows não tem leitura de texto instalada para o seu idioma.")
    limit = OcrEngine.max_image_dimension
    longest = max(image.width(), image.height())
    # Letras pequenas de tela são lidas melhor ampliadas.
    scale = min(2.0 if longest < 2500 else 1.0, limit / longest)
    if scale != 1.0:
        image = image.scaled(int(image.width() * scale), int(image.height() * scale),
                             Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    writer = DataWriter()
    writer.write_bytes(bytes(bits))
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.BGRA8, image.width(), image.height())

    async def recognize():
        return await engine.recognize_async(bitmap)

    lines = []
    for line in asyncio.run(recognize()).lines:
        boxes = [w.bounding_rect for w in line.words]
        lines.append(Line(line.text, min(b.x for b in boxes), min(b.y for b in boxes),
                          max(b.x + b.width for b in boxes), max(b.y + b.height for b in boxes)))
    return join_lines(lines)
