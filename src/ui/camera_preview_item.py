"""QPainter-based live camera preview (no QQuickImageProvider leaks)."""

from __future__ import annotations

import logging
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtQuick import QQuickPaintedItem

log = logging.getLogger(__name__)

CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)


class CameraPreviewItem(QQuickPaintedItem):
    """Paints the mirrored preview every 2nd/3rd frame with an optional HUD."""

    frameUpdated = pyqtSignal()  # noqa: N802 - QML name

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._image: QImage | None = None
        self._landmarks: list[list[tuple[float, float]]] = []
        self._gesture_text = ""
        self._confidence = 0.0
        self._fps = 0.0
        self._debug = False
        self._frame_counter = 0
        self.setAntialiasing(True)
        self.setOpaquePainting(False)

    # --------------------------------------------------------------- properties
    def _get_debug(self) -> bool:
        return self._debug

    def _set_debug(self, value: bool) -> None:
        self._debug = bool(value)
        self.update()

    debugMode = pyqtProperty(bool, _get_debug, _set_debug)  # noqa: N815

    def _get_gesture(self) -> str:
        return self._gesture_text

    gestureText = pyqtProperty(str, _get_gesture)  # noqa: N815

    def _get_fps(self) -> float:
        return self._fps

    fps = pyqtProperty(float, _get_fps)

    # ---------------------------------------------------------------------- api
    def update_frame(self, image: QImage) -> None:
        """Called from the camera thread signal; keeps a value copy."""
        if image.isNull():
            return
        self._frame_counter += 1
        if self._frame_counter % 2:
            return
        self._image = image.copy()
        self.update()
        self.frameUpdated.emit()

    def set_debug_data(self, landmarks, gesture: str = "",
                       confidence: float = 0.0, fps: float = 0.0) -> None:
        try:
            self._landmarks = [
                [(float(x), float(y)) for x, y, *_ in hand] for hand in landmarks
            ]
        except (TypeError, ValueError):
            self._landmarks = []
        self._gesture_text = str(gesture)
        self._confidence = float(confidence)
        self._fps = float(fps)
        if self._debug:
            self.update()

    def clear(self) -> None:
        self._image = None
        self._landmarks = []
        self.update()

    # -------------------------------------------------------------------- paint
    def paint(self, painter: QPainter) -> None:  # noqa: N802
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bounds = QRectF(0, 0, self.width(), self.height())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(12, 14, 18, 140))
        painter.drawRoundedRect(bounds, 14, 14)

        if self._image is not None and not self._image.isNull():
            painter.setOpacity(0.65)
            painter.drawImage(bounds, self._image)
            painter.setOpacity(1.0)

        painter.setPen(QPen(QColor(255, 255, 255, 40), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(bounds.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)

        if not self._debug:
            return

        for hand in self._landmarks:
            painter.setPen(QPen(QColor(96, 165, 250, 220), 1.4))
            for start, end in CONNECTIONS:
                if start < len(hand) and end < len(hand):
                    painter.drawLine(
                        QPointF(hand[start][0] * bounds.width(),
                                hand[start][1] * bounds.height()),
                        QPointF(hand[end][0] * bounds.width(),
                                hand[end][1] * bounds.height()))
            painter.setBrush(QColor(255, 255, 255, 210))
            for x, y in hand[:21]:
                painter.drawEllipse(
                    QPointF(x * bounds.width(), y * bounds.height()), 2.2, 2.2)

        painter.setPen(QColor(245, 247, 250, 235))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        font = painter.font()
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        label = f"{self._gesture_text or '—'}  {self._confidence:.0%}  {self._fps:.0f}fps"
        painter.drawText(bounds.adjusted(8, 8, -8, -8),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom),
                         label)
