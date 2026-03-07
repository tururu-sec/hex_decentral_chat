from __future__ import annotations

import queue
import threading
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .models import discovered_peer_to_dict
from .runner import run_backend
from .utils import row_to_dict


@dataclass
class HexChatBackend:
    """
    Backend для Hex.Team чата. Запускает libp2p в фоновом потоке.
    Синхронные методы можно вызывать из главного потока Kivy/CLI.
    """

    event_queue: queue.Queue = field(default_factory=lambda: queue.Queue(maxsize=256))
    _command_queue: queue.Queue = field(default_factory=queue.Queue)
    _thread: Optional[threading.Thread] = field(default=None)
    _port: int = 0
    _key_pair = None

    def start(self, port: int = 0, key_pair=None) -> str:
        """Запуск хоста в фоновом потоке. Возвращает peer_id после старта."""
        if self._thread is not None and self._thread.is_alive():
            return self.get_peer_id()
        self._port = port
        self._key_pair = key_pair
        ready = threading.Event()
        self._thread = threading.Thread(
            target=run_backend,
            args=(port, self._command_queue, self.event_queue, key_pair, ready),
            daemon=True,
        )
        self._thread.start()
        if not ready.wait(timeout=15.0):
            raise RuntimeError("Backend did not become ready in time")
        return self.get_peer_id()

    def stop(self) -> None:
        """Корректная остановка не реализована (trio.run блокирует)."""
        self._thread = None

    def _call(self, cmd: str, args: tuple = (), kwargs: dict | None = None, timeout: float = 10.0):
        if kwargs is None:
            kwargs = {}
        rq = queue.Queue()
        self._command_queue.put((cmd, args, kwargs, rq))
        out = rq.get(timeout=timeout)
        if isinstance(out, Exception):
            raise out
        return out

    def get_peer_id(self) -> str:
        return self._call("get_peer_id")

    def get_addrs(self) -> List[str]:
        return self._call("get_addrs")

    def list_peers(self) -> List[dict]:
        peers = self._call("list_peers")
        return [discovered_peer_to_dict(p) for p in peers]

    def list_chats(self) -> List[dict]:
        chats = self._call("list_chats")
        return [row_to_dict(row) for row in chats]

    def list_messages(self, chat_id: str, limit: int = 50) -> List[dict]:
        out = self._call("list_messages", (chat_id,), {"limit": limit})
        return [row_to_dict(row) for row in out]

    def get_chat_members(self, chat_id: str) -> List[str]:
        return self._call("get_chat_members", (chat_id,))

    def create_chat(self, name: str, peer_ids: List[str]) -> Tuple[str, str]:
        """Создать чат и отправить приглашения. Возвращает (chat_id, name)."""
        return self._call("create_chat", (name, peer_ids), timeout=30.0)

    def send_message(self, chat_id: str, text: str) -> None:
        self._call("send_message", (chat_id, text), timeout=30.0)

    def accept_invite(self, chat_id: str, from_peer: str, chat_name: str) -> None:
        self._call("accept_invite", (chat_id, from_peer, chat_name), timeout=15.0)

    def publish_common(self, text: str) -> None:
        self._call("publish_common", (text,))

    def poll_events(self):
        events = []
        while True:
            try:
                events.append(self.event_queue.get_nowait())
            except queue.Empty:
                break
        return events

