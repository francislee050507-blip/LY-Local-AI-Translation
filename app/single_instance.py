"""单实例保护：重复双击 exe 时唤起已有窗口，而不是开出第二个进程。

用 QLocalServer/QLocalSocket（Windows 上是命名管道），不需要额外依赖。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

PIPE_NAME = "LYTranslator.SingleInstance.v1"


class SingleInstance(QObject):
    activated = Signal()

    def __init__(self, key: str = PIPE_NAME, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.key = key
        self._server: Optional[QLocalServer] = None

    def try_start(self) -> bool:
        """返回 True 表示本进程是首个实例；False 表示已通知旧实例后应退出。"""
        probe = QLocalSocket()
        probe.connectToServer(self.key)
        if probe.waitForConnected(300):
            probe.write(b"show")
            probe.flush()
            probe.waitForBytesWritten(300)
            probe.disconnectFromServer()
            return False

        QLocalServer.removeServer(self.key)  # 清理上次异常退出留下的残骸
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)
        self._server.listen(self.key)
        return True

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            if conn is not None:
                conn.readyRead.connect(lambda c=conn: c.readAll())
                conn.disconnectFromServer()
        self.activated.emit()

    def close(self) -> None:
        if self._server is not None:
            self._server.close()
            QLocalServer.removeServer(self.key)
            self._server = None
