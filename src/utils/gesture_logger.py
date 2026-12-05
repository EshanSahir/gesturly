"""Gesture history buffer and its QAbstractListModel adapter."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from PyQt6.QtCore import QAbstractListModel, QModelIndex, Qt


@dataclass
class GestureLogEntry:
    ts: float
    gesture: str
    action: str
    confidence: float
    hand: str = ""

    def as_row(self) -> dict:
        return {
            "time": time.strftime("%H:%M:%S", time.localtime(self.ts)),
            "gesture": self.gesture,
            "action": self.action,
            "confidence": f"{self.confidence * 100:.0f}%",
            "hand": self.hand,
        }


class GestureLogger:
    """Keeps the last 50 gestures and notifies listeners."""

    def __init__(self, max_entries: int = 50) -> None:
        self._entries: deque[GestureLogEntry] = deque(maxlen=max_entries)
        self._listeners: list = []

    def log(self, gesture: str, action: str, confidence: float = 1.0,
            hand: str = "", ts: float | None = None) -> GestureLogEntry:
        entry = GestureLogEntry(ts if ts is not None else time.time(),
                                gesture, action, float(confidence), hand)
        self._entries.appendleft(entry)
        for callback in list(self._listeners):
            try:
                callback(entry)
            except Exception:  # pragma: no cover
                pass
        return entry

    def on_entry(self, callback) -> None:
        self._listeners.append(callback)

    @property
    def entries(self) -> list[GestureLogEntry]:
        return list(self._entries)

    def clear(self) -> None:
        self._entries.clear()


class GestureLogModel(QAbstractListModel):
    """Read-only Qt model for the Settings → Dashboard history table."""

    COLUMNS = ("time", "gesture", "action", "confidence", "hand")
    HEADERS = ("Time", "Gesture", "Action", "Confidence", "Hand")
    TimeRole = int(Qt.ItemDataRole.UserRole) + 1
    GestureRole = TimeRole + 1
    ActionRole = TimeRole + 2
    ConfidenceRole = TimeRole + 3
    HandRole = TimeRole + 4

    def __init__(self, logger: GestureLogger | None = None) -> None:
        super().__init__()
        self.logger = logger or GestureLogger()
        self.logger.on_entry(lambda _entry: self._refresh())

    def _refresh(self) -> None:
        try:
            self.layoutChanged.emit()
        except RuntimeError:  # pragma: no cover - app shutting down
            pass

    # -------------------------------------------------------------- interface
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.logger.entries)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.COLUMNS)

    def data(self, index: QModelIndex, role: int = int(Qt.ItemDataRole.DisplayRole)):
        if not index.isValid():
            return None
        entries = self.logger.entries
        if not (0 <= index.row() < len(entries)):
            return None
        entry = entries[index.row()]
        column = self.COLUMNS[index.column()] if index.column() < len(self.COLUMNS) else "time"
        if role in (int(Qt.ItemDataRole.DisplayRole), int(Qt.ItemDataRole.EditRole)):
            return entry.as_row()[column]
        return {
            self.TimeRole: entry.as_row()["time"],
            self.GestureRole: entry.gesture,
            self.ActionRole: entry.action,
            self.ConfidenceRole: entry.confidence,
            self.HandRole: entry.hand,
        }.get(role)

    def roleNames(self) -> dict[int, bytes]:  # noqa: N802
        return {
            self.TimeRole: b"time",
            self.GestureRole: b"gesture",
            self.ActionRole: b"action",
            self.ConfidenceRole: b"confidence",
            self.HandRole: b"hand",
        }

    def headerData(self, section: int, orientation: Qt.Orientation,  # noqa: N802
                   role: int = int(Qt.ItemDataRole.DisplayRole)):
        if role != int(Qt.ItemDataRole.DisplayRole):
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.HEADERS):
            return self.HEADERS[section]
        return None
