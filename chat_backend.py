#!/usr/bin/env python3
"""
Hex.Team – backend P2P-чата для использования из Kivy (или другого UI).

Запускает libp2p host в фоновом потоке (trio), предоставляет синхронный API
и очередь событий для обновления UI без блокировки главного потока.
"""

from __future__ import annotations

import json
import logging
import queue
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import trio
from libp2p import new_host
from libp2p.abc import PeerInfo
from libp2p.crypto.secp256k1 import create_new_key_pair
from libp2p.custom_types import TProtocol
from libp2p.discovery.events.peerDiscovery import peerDiscovery
from libp2p.network.stream.exceptions import StreamEOF
from libp2p.network.stream.net_stream import INetStream
from libp2p.peer.id import ID
from libp2p.tools.async_service.trio_service import background_trio_service

import hex_chat_db as db

# GossipSub/Pubsub — опционально (общий канал)
try:
    from libp2p.pubsub.gossipsub import GossipSub
    from libp2p.pubsub.pubsub import Pubsub
    _GOSSIPSUB_AVAILABLE = True
except Exception:  # noqa: BLE001
    GossipSub = None  # type: ignore
    Pubsub = None  # type: ignore
    _GOSSIPSUB_AVAILABLE = False

logging.getLogger("multiaddr").setLevel(logging.WARNING)
logging.getLogger("libp2p").setLevel(logging.WARNING)
# Убираем шум от неудачных TCP-подключений (пир сменил порт, другая сеть и т.д.)
logging.getLogger("libp2p.transport.tcp.tcp").setLevel(logging.CRITICAL)
logging.getLogger("libp2p.network.swarm").setLevel(logging.WARNING)
logger = logging.getLogger("hex_chat.backend")
logger.setLevel(logging.INFO)

CHAT_PROTOCOL_ID = TProtocol("/hexteam/chat/1.0.0")
MAX_READ_LEN = 2**16

# Типы событий для UI (Kivy читает из event_queue)
EVENT_PEER_ADDED = "peer_added"
EVENT_PEER_CONNECTED = "peer_connected"
EVENT_PEER_LEFT = "peer_left"
EVENT_INVITE = "invite"
EVENT_MESSAGE = "message"
EVENT_COMMON_MESSAGE = "common_message"  # сообщение в общий канал (GossipSub)

# Общий канал (один топик для всех в сети)
COMMON_TOPIC = "hex-chat-common"


@dataclass
class DiscoveredPeer:
    peer_id: str
    addr_str: str
    last_seen: float


def _peer_info_to_dict(p: DiscoveredPeer) -> dict:
    return {"peer_id": p.peer_id, "addr_str": p.addr_str, "last_seen": p.last_seen}


def _row_to_dict(row: Any) -> dict:
    """sqlite3.Row -> dict (совместимость со всеми версиями Python)."""
    return {k: row[k] for k in row.keys()} if hasattr(row, "keys") else dict(row)


class PeerDirectory:
    def __init__(self) -> None:
        self._peers: Dict[str, DiscoveredPeer] = {}
        self._lock = threading.Lock()

    def update_from_mdns(self, peerinfo: PeerInfo) -> None:
        pid = str(peerinfo.peer_id)
        addr_str = str(peerinfo.addrs[0]) if peerinfo.addrs else ""
        now = time.time()
        with self._lock:
            self._peers[pid] = DiscoveredPeer(peer_id=pid, addr_str=addr_str, last_seen=now)
        db.upsert_peer(pid)
        logger.info("Найден пир через mDNS: %s %s", pid, addr_str)

    def list_peers(self) -> List[DiscoveredPeer]:
        with self._lock:
            return sorted(self._peers.values(), key=lambda x: x.last_seen, reverse=True)


def _register_mdns(peer_dir: PeerDirectory, host=None) -> None:
    """Регистрация обработчика mDNS. Если передан host — добавляем адреса в peerstore с TTL 600 с.
    Иначе при отправке будет «No known addresses» (встроенный mDNS ставит TTL=10 с, адреса истекают)."""

    def on_peer_discovery(peerinfo: PeerInfo) -> None:
        try:
            peer_dir.update_from_mdns(peerinfo)
            if host is not None and peerinfo.addrs:
                try:
                    host.get_peerstore().add_addrs(peerinfo.peer_id, peerinfo.addrs, 600)
                except Exception as e:  # noqa: BLE001
                    logger.debug("peerstore.add_addrs: %s", e)
        except Exception as exc:
            logger.error("Ошибка в on_peer_discovery: %s", exc)

    peerDiscovery.register_peer_discovered_handler(on_peer_discovery)


async def _handle_chat_stream(
    stream: INetStream,
    local_peer_id: str,
    invite_send_channel: trio.MemorySendChannel,
    message_callback: Callable[[dict], None],
) -> None:
    try:
        while True:
            try:
                raw = await stream.read(MAX_READ_LEN)
            except StreamEOF:
                # Отправитель закрыл стрим после отправки — нормальное завершение
                break
            if not raw:
                break
            try:
                msg = json.loads(raw.decode("utf8"))
            except Exception as e:
                logger.warning("Не удалось распарсить входящее сообщение: %s", e)
                continue

            kind = msg.get("kind")
            if kind == "invite":
                await invite_send_channel.send(msg)
            elif kind == "invite_accept":
                chat_id = msg.get("chat_id")
                from_peer = msg.get("from_peer")
                chat_name = msg.get("chat_name", f"chat-{chat_id}")
                if chat_id and from_peer:
                    if db.chat_exists(chat_id):
                        db.add_chat_members(chat_id, [from_peer])
                    else:
                        db.create_chat(chat_id, chat_name, members=[local_peer_id, from_peer])
                    logger.info("Пир %s принял приглашение в чат %s", from_peer, chat_id)
            elif kind == "chat_message":
                chat_id = msg.get("chat_id")
                from_peer = msg.get("from_peer")
                content = msg.get("content", "")
                try:
                    ts = msg.get("ts", time.time())
                    ts = float(ts) if ts is not None else time.time()
                except (TypeError, ValueError):
                    ts = time.time()
                if chat_id and from_peer is not None and content is not None:
                    if not db.chat_exists(chat_id):
                        db.create_chat(chat_id, f"chat-{chat_id[:6]}", members=[local_peer_id, str(from_peer)])
                    db.save_message(chat_id, str(from_peer), str(content), ts=ts)
                    try:
                        message_callback({"chat_id": chat_id, "from_peer": str(from_peer), "content": str(content), "ts": ts})
                    except Exception as cb_err:  # noqa: BLE001
                        logger.warning("message_callback: %s", cb_err)
            else:
                logger.debug("Получено сообщение неизвестного типа: %s", msg)
    except Exception as e:
        logger.exception("Ошибка в handle_chat_stream: %s", e)
    finally:
        try:
            await stream.close()
        except Exception:  # noqa: BLE001
            pass


async def _send_invite(host, peer_id_str: str, chat_id: str, chat_name: str) -> None:
    from libp2p.peer.id import ID
    peer_id = ID.from_base58(peer_id_str)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {"kind": "invite", "chat_id": chat_id, "chat_name": chat_name, "from_peer": str(host.get_id())}
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()
    logger.info("Отправлено приглашение в чат %s пиру %s", chat_id, peer_id_str)


async def _send_invite_accept(host, peer_id_str: str, chat_id: str, chat_name: str) -> None:
    from libp2p.peer.id import ID
    peer_id = ID.from_base58(peer_id_str)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {"kind": "invite_accept", "chat_id": chat_id, "chat_name": chat_name, "from_peer": str(host.get_id())}
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()
    logger.info("Отправлено подтверждение приглашения в чат %s пиру %s", chat_id, peer_id_str)


async def _send_chat_message(host, chat_id: str, to_peer_id: str, content: str) -> None:
    from libp2p.peer.id import ID
    peer_id = ID.from_base58(to_peer_id)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {"kind": "chat_message", "chat_id": chat_id, "from_peer": str(host.get_id()), "content": content, "ts": time.time()}
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()


async def _process_incoming_invites(
    host,
    local_peer_id: str,
    invite_recv_channel: trio.MemoryReceiveChannel,
    invite_callback: Callable[[dict], None],
) -> None:
    """Кладёт входящие приглашения в callback (очередь событий для UI). Принятие — через accept_invite()."""
    async for invite in invite_recv_channel:
        chat_id = invite.get("chat_id")
        from_peer = invite.get("from_peer")
        chat_name = invite.get("chat_name", f"chat-{chat_id}")
        if not chat_id or not from_peer:
            continue
        invite_callback({"chat_id": chat_id, "from_peer": from_peer, "chat_name": chat_name})


def _run_backend(
    port: int,
    command_queue: queue.Queue,
    event_queue: queue.Queue,
    key_pair=None,
    ready_event: Optional[threading.Event] = None,
) -> None:
    from libp2p.utils.address_validation import find_free_port, get_available_interfaces

    db.init_db()
    if port <= 0:
        port = find_free_port()
    if key_pair is None:
        secret = secrets.token_bytes(32)
        key_pair = create_new_key_pair(secret)
    listen_addrs = get_available_interfaces(port)
    peer_dir = PeerDirectory()
    host = new_host(key_pair=key_pair, enable_mDNS=True)
    _register_mdns(peer_dir, host)
    invite_send_channel, invite_recv_channel = trio.open_memory_channel(32)

    def put_event(ev: str, data: dict) -> None:
        try:
            event_queue.put_nowait((ev, data))
        except queue.Full:
            logger.warning("Event queue full, dropping event %s", ev)

    async def _run() -> None:
        local_peer_id = str(host.get_id())

        async def stream_handler(stream: INetStream) -> None:
            await _handle_chat_stream(
                stream,
                local_peer_id,
                invite_send_channel,
                lambda m: put_event(EVENT_MESSAGE, m),
            )

        host.set_stream_handler(CHAT_PROTOCOL_ID, stream_handler)

        connected_peers: set = set()

        async def connect_to_new_peers_loop() -> None:
            """Периодически подключаемся к обнаруженным пирам (нужно для GossipSub и для стримов)."""
            while True:
                await trio.sleep(2)
                for peer in peer_dir.list_peers():
                    if peer.peer_id in connected_peers:
                        continue
                    try:
                        pid = ID.from_base58(peer.peer_id)
                        addrs = host.get_peerstore().addrs(pid)
                        if addrs:
                            info = PeerInfo(pid, addrs)
                            await host.connect(info)
                            connected_peers.add(peer.peer_id)
                            put_event(EVENT_PEER_CONNECTED, {"peer_id": peer.peer_id})
                    except Exception as e:  # noqa: BLE001
                        logger.debug("connect to %s: %s", peer.peer_id[:16], e)

        async def common_receive_loop(subscription) -> None:
            while True:
                try:
                    message = await subscription.get()
                    peer_id = ID(message.from_id).to_base58()
                    text = message.data.decode("utf-8", errors="replace")
                    put_event(EVENT_COMMON_MESSAGE, {"from_peer": peer_id, "content": text})
                except trio.Cancelled:
                    break
                except Exception as e:
                    logger.debug("common_receive_loop: %s", e)
                    await trio.sleep(1)

        pubsub_for_commands = None
        if _GOSSIPSUB_AVAILABLE and GossipSub is not None and Pubsub is not None:
            try:
                gossipsub = GossipSub(
                    protocols=[TProtocol("/meshsub/1.0.0")],
                    degree=3,
                    degree_low=2,
                    degree_high=4,
                    direct_peers=None,
                    time_to_live=60,
                    gossip_window=2,
                    gossip_history=5,
                    heartbeat_initial_delay=2.0,
                    heartbeat_interval=5,
                )
                pubsub_for_commands = Pubsub(host, gossipsub)
                logger.info("Общий канал (GossipSub) включён: топик %s", COMMON_TOPIC)
            except Exception as e:
                logger.warning("GossipSub не запущен: %s", e)
                pubsub_for_commands = None

        async with host.run(listen_addrs=listen_addrs), trio.open_nursery() as nursery:
            nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)
            nursery.start_soon(
                _process_incoming_invites,
                host,
                local_peer_id,
                invite_recv_channel,
                lambda inv: put_event(EVENT_INVITE, inv),
            )
            nursery.start_soon(connect_to_new_peers_loop)

            if pubsub_for_commands is not None:
                async def run_pubsub_common_channel() -> None:
                    async with background_trio_service(pubsub_for_commands):
                        async with background_trio_service(gossipsub):
                            await pubsub_for_commands.wait_until_ready()
                            sub = await pubsub_for_commands.subscribe(COMMON_TOPIC)
                            nursery.start_soon(common_receive_loop, sub)
                            await trio.sleep_forever()
                nursery.start_soon(run_pubsub_common_channel)

            # Обработчик команд из главного потока (Kivy/CLI)
            async def process_commands(pubsub_obj=None) -> None:
                if ready_event:
                    await trio.to_thread.run_sync(ready_event.set)
                while True:
                    try:
                        cmd, args, kwargs, result_q = await trio.to_thread.run_sync(
                            command_queue.get
                        )
                    except trio.Cancelled:
                        break
                    try:
                        if cmd == "list_peers":
                            result_q.put(peer_dir.list_peers())
                        elif cmd == "list_chats":
                            result_q.put(db.list_chats())
                        elif cmd == "list_messages":
                            result_q.put(db.list_messages(*args, **kwargs))
                        elif cmd == "get_chat_members":
                            result_q.put(db.get_chat_members(*args, **kwargs))
                        elif cmd == "create_chat":
                            name, peer_ids = args[0], args[1]
                            chat_id = str(uuid.uuid4())
                            members = [local_peer_id] + list(peer_ids)
                            db.create_chat(chat_id, name, members=members)
                            async def send_all_invites() -> None:
                                async with trio.open_nursery() as inv_nursery:
                                    for pid in peer_ids:
                                        inv_nursery.start_soon(_send_invite, host, pid, chat_id, name)
                            try:
                                await send_all_invites()
                            except Exception as e:
                                logger.error("Ошибка при отправке приглашений: %s", e)
                            result_q.put((chat_id, name))
                        elif cmd == "send_message":
                            chat_id, text = args[0], args[1]
                            members = db.get_chat_members(chat_id)
                            for peer_id in members:
                                if peer_id == local_peer_id:
                                    continue
                                try:
                                    await _send_chat_message(host, chat_id, peer_id, text)
                                except Exception as e:
                                    logger.error("Не удалось отправить сообщение пиру %s: %s", peer_id, e)
                            db.save_message(chat_id, local_peer_id, text)
                            result_q.put(None)
                        elif cmd == "accept_invite":
                            chat_id, from_peer, chat_name = args[0], args[1], args[2]
                            db.create_chat(chat_id, chat_name, members=[local_peer_id, from_peer])
                            await _send_invite_accept(host, from_peer, chat_id, chat_name)
                            result_q.put(None)
                        elif cmd == "get_peer_id":
                            result_q.put(local_peer_id)
                        elif cmd == "get_addrs":
                            result_q.put([str(a) for a in host.get_addrs()])
                        elif cmd == "publish_common":
                            text = args[0]
                            if pubsub_obj is not None:
                                await pubsub_obj.publish(COMMON_TOPIC, text.encode("utf-8"))
                                result_q.put(None)
                            else:
                                result_q.put(RuntimeError("Общий канал (GossipSub) не включён"))
                        else:
                            result_q.put(NotImplementedError(cmd))
                    except Exception as e:
                        logger.exception("Command %s failed: %s", cmd, e)
                        result_q.put(e)

            nursery.start_soon(process_commands, pubsub_for_commands)

    trio.run(_run)


@dataclass
class HexChatBackend:
    """
    Backend для Hex.Team чата. Запускает libp2p в фоновом потоке.
    Синхронные методы можно вызывать из главного потока Kivy.
    События приходят в event_queue:
    - EVENT_INVITE / EVENT_MESSAGE — личные/групповые чаты (стримы);
    - EVENT_PEER_CONNECTED — пир подключился (авто-подключение к найденным);
    - EVENT_COMMON_MESSAGE — сообщение в общий канал (GossipSub, топик hex-chat-common).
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
            target=_run_backend,
            args=(port, self._command_queue, self.event_queue, key_pair, ready),
            daemon=True,
        )
        self._thread.start()
        if not ready.wait(timeout=15.0):
            raise RuntimeError("Backend did not become ready in time")
        return self.get_peer_id()

    def stop(self) -> None:
        """Корректная остановка не реализована (trio.run блокирует). Для выхода можно закрыть приложение."""
        self._thread = None

    def get_peer_id(self) -> str:
        rq = queue.Queue()
        self._command_queue.put(("get_peer_id", (), {}, rq))
        out = rq.get(timeout=10.0)
        if isinstance(out, Exception):
            raise out
        return out

    def get_addrs(self) -> List[str]:
        rq = queue.Queue()
        self._command_queue.put(("get_addrs", (), {}, rq))
        out = rq.get(timeout=10.0)
        if isinstance(out, Exception):
            raise out
        return out

    def list_peers(self) -> List[dict]:
        rq = queue.Queue()
        self._command_queue.put(("list_peers", (), {}, rq))
        peers = rq.get(timeout=10.0)
        if isinstance(peers, Exception):
            raise peers
        return [_peer_info_to_dict(p) for p in peers]

    def list_chats(self) -> List[dict]:
        rq = queue.Queue()
        self._command_queue.put(("list_chats", (), {}, rq))
        chats = rq.get(timeout=10.0)
        if isinstance(chats, Exception):
            raise chats
        return [_row_to_dict(row) for row in chats]

    def list_messages(self, chat_id: str, limit: int = 50) -> List[dict]:
        rq = queue.Queue()
        self._command_queue.put(("list_messages", (chat_id,), {"limit": limit}, rq))
        out = rq.get(timeout=10.0)
        if isinstance(out, Exception):
            raise out
        return [_row_to_dict(row) for row in out]

    def get_chat_members(self, chat_id: str) -> List[str]:
        rq = queue.Queue()
        self._command_queue.put(("get_chat_members", (chat_id,), {}, rq))
        out = rq.get(timeout=10.0)
        if isinstance(out, Exception):
            raise out
        return out

    def create_chat(self, name: str, peer_ids: List[str]) -> Tuple[str, str]:
        """Создать чат и отправить приглашения. Возвращает (chat_id, name)."""
        rq = queue.Queue()
        self._command_queue.put(("create_chat", (name, peer_ids), {}, rq))
        out = rq.get(timeout=30.0)
        if isinstance(out, Exception):
            raise out
        return out

    def send_message(self, chat_id: str, text: str) -> None:
        rq = queue.Queue()
        self._command_queue.put(("send_message", (chat_id, text), {}, rq))
        out = rq.get(timeout=30.0)
        if isinstance(out, Exception):
            raise out

    def accept_invite(self, chat_id: str, from_peer: str, chat_name: str) -> None:
        rq = queue.Queue()
        self._command_queue.put(("accept_invite", (chat_id, from_peer, chat_name), {}, rq))
        out = rq.get(timeout=15.0)
        if isinstance(out, Exception):
            raise out

    def publish_common(self, text: str) -> None:
        """Отправить сообщение в общий канал (GossipSub). Все подписанты топика получат его."""
        rq = queue.Queue()
        self._command_queue.put(("publish_common", (text,), {}, rq))
        out = rq.get(timeout=10.0)
        if isinstance(out, Exception):
            raise out

    def poll_events(self) -> List[Tuple[str, dict]]:
        """Забрать все накопившиеся события из очереди (вызывать из UI, например по Clock)."""
        events = []
        while True:
            try:
                events.append(self.event_queue.get_nowait())
            except queue.Empty:
                break
        return events
