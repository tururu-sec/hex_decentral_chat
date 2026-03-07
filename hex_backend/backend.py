from __future__ import annotations

import queue
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import uuid

from hex_backend.entities.chat import discovered_chat_to_dict
from hex_backend.models import discovered_peer_to_dict
from hex_backend.entities.message import Message
from hex_backend.entities.chat import Chat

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

    def start(self, port: int = 0, key_pair=None, password: str = '', username: str = '', no_use_db: bool = False) -> str:

        """Запуск хоста в фоновом потоке. Возвращает peer_id после старта."""
        if self._thread is not None and self._thread.is_alive():
            return self.get_peer_id()
        self._port = port
        self._key_pair = key_pair
        ready = threading.Event()
        self._thread = threading.Thread(
            target=run_backend,
            args=(port, self._command_queue, self.event_queue, key_pair, ready, password, username, no_use_db),
            daemon=True,
        )
        self._thread.start()
        if not ready.wait(timeout=15.0):
            raise RuntimeError("Backend did not become ready in time")
        return self.get_peer_id()
    def _call(self, cmd: str, args: tuple = (), kwargs: dict | None = None, timeout: float = 20.0):
        if kwargs is None:
            kwargs = {}
        rq = queue.Queue()
        self._command_queue.put((cmd, args, kwargs, rq))
        out = rq.get(timeout=timeout)
        if isinstance(out, Exception):
            raise out
        return out
    
    def stop(self) -> None:
        self._call("stop")
        """Корректная остановка не реализована (trio.run блокирует)."""
        self._thread = None

    def get_peer_id(self) -> str:
        return self._call("get_peer_id")

    def get_addrs(self) -> List[str]:
        return self._call("get_addrs")

    def list_chats(self) -> List[dict]:
        chats: Dict[str, Chat] = self._call("list_chats")
        return [{"chat_id": p[0], "count": len(p[1].peers)} for p in chats.items()]
    
    def list_peers(self) -> List[dict]:
        chats = self._call("list_peers")
        return [discovered_peer_to_dict(p) for p in chats]

    def publish_common(self, text: str) -> None:
        self._call("publish_common", (text,))

    def send_message(self, chat_id: uuid.UUID, text: str):
        peer_id = self._call("get_peer_id")
        self._call("send_message", (chat_id, text, peer_id))
    
    def save_message(self, msg: Message):
        self._call("save_message", (msg,))
    
    def create_chat(self, pid):
        self._call("create_chat", (pid,))

    def create(self, pid, add):
        self._call("create", (pid,add,))
        
    def get_messages(self, msg: Message):
        return self._call("get_messages", (msg,))

    def poll_events(self):
        events = []
        while True:
            try:
                events.append(self.event_queue.get_nowait())
            except queue.Empty:
                break
        return events

