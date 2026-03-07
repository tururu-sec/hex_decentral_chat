#!/usr/bin/env python3
"""
Hex.Team – простой P2P-чат поверх py-libp2p с mDNS и локальной SQLite.

Возможности:
- поиск устройств в локальной сети через mDNS;
- отображение найденных пиров;
- предложение создать зашифрованный (на уровне транспорта libp2p) чат 1:1 или групповой;
- по обоюдному согласию создаётся чат, сообщения сохраняются в SQLite;
- можно приглашать сразу нескольких пользователей в один чат.

Каждый экземпляр скрипта запускается на своём устройстве / машине.
"""

from __future__ import annotations

import argparse
import json
import logging
import secrets
import sys
import time
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional

import trio
from multiaddr import Multiaddr

from libp2p import new_host
from libp2p.abc import PeerInfo
from libp2p.crypto.secp256k1 import create_new_key_pair
from libp2p.custom_types import TProtocol
from libp2p.discovery.events.peerDiscovery import peerDiscovery
from libp2p.network.stream.net_stream import INetStream

import hex_chat_db as db

# Конфигурация логирования
logging.basicConfig(level=logging.INFO)
logging.getLogger("multiaddr").setLevel(logging.WARNING)
logging.getLogger("libp2p").setLevel(logging.WARNING)
logger = logging.getLogger("hex_chat")
logger.setLevel(logging.INFO)

# Идентификатор протокола чата
CHAT_PROTOCOL_ID = TProtocol("/hexteam/chat/1.0.0")
MAX_READ_LEN = 2**16


@dataclass
class DiscoveredPeer:
    peer_id: str
    addr_str: str
    last_seen: float


class PeerDirectory:
    """
    Память об обнаруженных пиорах, синхронизированная с SQLite.
    """

    def __init__(self) -> None:
        self._peers: Dict[str, DiscoveredPeer] = {}

    def update_from_mdns(self, peerinfo: PeerInfo) -> None:
        pid = str(peerinfo.peer_id)
        # Берём первый адрес как «основной» для отображения.
        # Multiaddr в py-libp2p приводится к строке через str(...).
        #print(peerinfo.addrs)
        if peerinfo.addrs:
            try:
                addr_str = str(peerinfo.addrs[0])
            except Exception:  # noqa: BLE001
                addr_str = ""
        else:
            addr_str = ""
        now = time.time()
        peer = DiscoveredPeer(peer_id=pid, addr_str=addr_str, last_seen=now)
        self._peers[pid] = peer
        db.upsert_peer(pid)
        logger.info("Найден пир через mDNS: %s %s", pid, addr_str)

    def list_peers(self) -> List[DiscoveredPeer]:
        return sorted(self._peers.values(), key=lambda p: p.last_seen, reverse=True)

    def get(self, peer_id: str) -> Optional[DiscoveredPeer]:
        return self._peers.get(peer_id)


async def ask_user(prompt: str) -> str:
    """
    Безопасный для trio способ спросить пользователя (stdin в отдельном потоке).
    """

    def _inner() -> str:
        return input(prompt)

    return await trio.to_thread.run_sync(_inner)


async def handle_chat_stream(
    stream: INetStream,
    local_peer_id: str,
    invite_send_channel: trio.MemorySendChannel,
) -> None:
    """
    Обработчик входящих потоков нашего протокола.

    Входящие JSON-сообщения:
    - kind: "invite" – приглашение в чат;
    - kind: "invite_accept" – подтверждение приглашения;
    - kind: "chat_message" – текстовое сообщение.
    """

    try:
        while True:
            raw = await stream.read(MAX_READ_LEN)
            if not raw:
                break
            try:
                msg = json.loads(raw.decode("utf8"))
            except Exception as e:  # noqa: BLE001
                logger.warning("Не удалось распарсить входящее сообщение: %s", e)
                continue

            kind = msg.get("kind")
            if kind == "invite":
                # Передаём приглашение в отдельную очередь, чтобы не блокировать обработчик.
                await invite_send_channel.send(msg)
            elif kind == "invite_accept":
                chat_id = msg.get("chat_id")
                from_peer = msg.get("from_peer")
                chat_name = msg.get("chat_name", f"chat-{chat_id}")
                if chat_id and from_peer:
                    # Создаём (или обновляем) чат в локальной БД.
                    db.create_chat(chat_id, chat_name, members=[local_peer_id, from_peer])
                    logger.info(
                        "Пир %s принял приглашение в чат %s",
                        from_peer,
                        chat_id,
                    )
                else:
                    logger.warning("invite_accept без chat_id/from_peer: %s", msg)
            elif kind == "chat_message":
                chat_id = msg.get("chat_id")
                from_peer = msg.get("from_peer")
                content = msg.get("content", "")
                ts = msg.get("ts", time.time())
                if chat_id and from_peer and content:
                    if not db.chat_exists(chat_id):
                        # Если чата ещё нет локально, создаём его с техническим именем.
                        db.create_chat(chat_id, f"chat-{chat_id[:6]}", members=[local_peer_id, from_peer])
                    db.save_message(chat_id, from_peer, content, ts=ts)
                    ts_str = time.strftime("%H:%M:%S", time.localtime(ts))
                    print(f"\n[{ts_str}] {from_peer} @ {chat_id[:6]}: {content}")
                else:
                    logger.warning("Неполное chat_message: %s", msg)
            else:
                logger.debug("Получено сообщение неизвестного типа: %s", msg)
    except Exception as e:  # noqa: BLE001
        logger.error("Ошибка в handle_chat_stream: %s", e)
    finally:
        await stream.close()


async def send_invite(
    host,
    peer_id_str: str,
    chat_id: str,
    chat_name: str,
) -> None:
    """
    Отправить приглашение в чат указанному пиру.
    """

    from libp2p.peer.id import ID  # локальный импорт, чтобы не тянуть раньше времени

    peer_id = ID.from_base58(peer_id_str)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])

    msg = {
        "kind": "invite",
        "chat_id": chat_id,
        "chat_name": chat_name,
        "from_peer": str(host.get_id()),
    }
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()
    logger.info("Отправлено приглашение в чат %s пиру %s", chat_id, peer_id_str)


async def send_invite_accept(
    host,
    peer_id_str: str,
    chat_id: str,
    chat_name: str,
) -> None:
    """
    Отправить подтверждение приглашения.
    """

    from libp2p.peer.id import ID

    peer_id = ID.from_base58(peer_id_str)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {
        "kind": "invite_accept",
        "chat_id": chat_id,
        "chat_name": chat_name,
        "from_peer": str(host.get_id()),
    }
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()
    logger.info("Отправлено подтверждение приглашения в чат %s пиру %s", chat_id, peer_id_str)


async def send_chat_message(
    host,
    chat_id: str,
    to_peer_id: str,
    content: str,
) -> None:
    """
    Отправить текстовое сообщение конкретному участнику чата.
    """

    from libp2p.peer.id import ID

    peer_id = ID.from_base58(to_peer_id)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {
        "kind": "chat_message",
        "chat_id": chat_id,
        "from_peer": str(host.get_id()),
        "content": content,
        "ts": time.time(),
    }
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()


async def process_incoming_invites(
    host,
    local_peer_id: str,
    invite_recv_channel: trio.MemoryReceiveChannel,
) -> None:
    """
    Фонова задача, обрабатывающая входящие приглашения.
    Спрашивает пользователя, принять ли их, и при согласии создаёт чат и шлёт invite_accept.
    """

    async for invite in invite_recv_channel:
        chat_id = invite.get("chat_id")
        from_peer = invite.get("from_peer")
        chat_name = invite.get("chat_name", f"chat-{chat_id}")
        if not chat_id or not from_peer:
            logger.warning("Получено битое приглашение: %s", invite)
            continue

        # Яркое уведомление, даже если в этот момент пользователь в меню.
        print("\n" + "=" * 60)
        print("*** НОВОЕ ПРИГЛАШЕНИЕ В ЧАТ ***")
        print(
            f"Пир {from_peer} приглашает вас в чат '{chat_name}' (id={chat_id[:8]})."
        )
        print("Чтобы ответить, завершите ввод текущей команды и следуйте подсказке.")
        print("=" * 60 + "\n")
        answer = (await ask_user("Принять? [y/N]: ")).strip().lower()
        if answer != "y":
            logger.info("Приглашение в чат отклонено.")
            continue

        # Обновляем / создаём чат и участников в БД.
        db.create_chat(chat_id, chat_name, members=[local_peer_id, from_peer])
        await send_invite_accept(host, from_peer, chat_id, chat_name)
        logger.info("Чат %s принят и сохранён локально.", chat_id)


async def ui_loop(host, peer_dir: PeerDirectory) -> None:
    """
    Простейший текстовый UI.
    """

    local_peer_id = str(host.get_id())
    print(f"Ваш peer_id: {local_peer_id}")
    print("mDNS включён, ожидание других узлов в локальной сети...\n")

    while True:
        print("\n=== Hex.Team mDNS чат ===")
        print("1) Показать найденные устройства")
        print("2) Создать новый чат и пригласить пользователей")
        print("3) Показать существующие чаты")
        print("4) Открыть чат и отправить сообщение")
        print("5) Выход")

        choice = (await ask_user("Выберите пункт: ")).strip()

        if choice == "1":
            peers = peer_dir.list_peers()
            if not peers:
                print("Пиры пока не найдены. Убедитесь, что скрипт запущен на других устройствах.")
            else:
                print("\nНайденные устройства:")
                for idx, p in enumerate(peers, start=1):
                    ts_str = time.strftime("%H:%M:%S", time.localtime(p.last_seen))
                    print(f"{idx}) {p.peer_id} @ {p.addr_str} (last_seen={ts_str})")

        elif choice == "2":
            await create_chat_interactive(host, peer_dir, local_peer_id)

        elif choice == "3":
            chats = db.list_chats()
            if not chats:
                print("Чатов пока нет.")
            else:
                print("\nЧаты:")
                for idx, row in enumerate(chats, start=1):
                    members = (row["members"] or "").split(",") if row["members"] else []
                    created = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row["created_at"]))
                    print(
                        f"{idx}) {row['name']} (id={row['chat_id'][:8]}), "
                        f"участники={len(members)}, создан={created}"
                    )

        elif choice == "4":
            await open_chat_interactive(host, local_peer_id)

        elif choice == "5":
            print("Завершение работы...")
            return

        else:
            print("Неверный выбор. Повторите.")


async def create_chat_interactive(
    host,
    peer_dir: PeerDirectory,
    local_peer_id: str,
) -> None:
    """
    Создать чат и пригласить в него один или несколько пиров из списка найденных.
    """

    peers = peer_dir.list_peers()
    if not peers:
        print("Нет доступных пиров. Подождите mDNS-обнаружения.")
        return

    print("\nДоступные пиры:")
    for idx, p in enumerate(peers, start=1):
        print(f"{idx}) {p.peer_id} @ {p.addr_str}")

    raw_idx = (await ask_user("Введите номера пиров через запятую (например, 1,2): ")).strip()
    if not raw_idx:
        print("Ничего не выбрано.")
        return

    try:
        indices = {int(x.strip()) for x in raw_idx.split(",") if x.strip()}
    except ValueError:
        print("Неверный формат номеров.")
        return

    selected: List[DiscoveredPeer] = []
    for i in indices:
        if 1 <= i <= len(peers):
            selected.append(peers[i - 1])

    if not selected:
        print("Не выбрано ни одного корректного пира.")
        return

    chat_name = (await ask_user("Название чата: ")).strip() or "HexChat"
    chat_id = str(uuid.uuid4())

    # добавляем себя и выбранных в локальную БД
    members = [local_peer_id] + [p.peer_id for p in selected]
    db.create_chat(chat_id, chat_name, members=members)

    # отправляем приглашения каждому выбранному пиру
    for peer in selected:
        try:
            await send_invite(host, peer.peer_id, chat_id, chat_name)
        except Exception as e:  # noqa: BLE001
            logger.error("Не удалось отправить приглашение %s: %s", peer.peer_id, e)

    print(
        f"Создан локальный чат '{chat_name}' (id={chat_id[:8]}). "
        "Ожидаем подтверждения от приглашённых участников."
    )


async def open_chat_interactive(host, local_peer_id: str) -> None:
    """
    Открыть существующий чат и отправить в него одно сообщение.
    Для MVP: разовая отправка; при необходимости можно обернуть в цикл.
    """

    chats = db.list_chats()
    if not chats:
        print("Чатов пока нет.")
        return

    print("\nЧаты:")
    for idx, row in enumerate(chats, start=1):
        print(f"{idx}) {row['name']} (id={row['chat_id'][:8]})")

    raw = (await ask_user("Выберите чат по номеру: ")).strip()
    try:
        idx = int(raw)
    except ValueError:
        print("Неверный номер.")
        return

    if not (1 <= idx <= len(chats)):
        print("Номер вне диапазона.")
        return

    chat_row = chats[idx - 1]
    chat_id = chat_row["chat_id"]
    name = chat_row["name"]
    print(f"Открыт чат '{name}' (id={chat_id[:8]}).")

    # показываем последние сообщения
    history = db.list_messages(chat_id, limit=20)
    if history:
        print("\nПоследние сообщения:")
        for row in history:
            ts_str = time.strftime("%H:%M:%S", time.localtime(row["ts"]))
            print(f"[{ts_str}] {row['sender_id']}: {row['content']}")

    text = (await ask_user("Введите текст сообщения (пусто — отмена): ")).strip()
    if not text:
        print("Сообщение не отправлено.")
        return

    members = db.get_chat_members(chat_id)
    # шлём всем участникам, кроме себя
    for peer_id in members:
        if peer_id == local_peer_id:
            continue
        try:
            # Отправляем сообщения последовательно — для небольших групп этого достаточно.
            await send_chat_message(host, chat_id, peer_id, text)
        except Exception as e:  # noqa: BLE001
            logger.error("Не удалось отправить сообщение пиру %s: %s", peer_id, e)

    db.save_message(chat_id, local_peer_id, text)
    print("Сообщение отправлено.")


def register_mdns(peer_dir: PeerDirectory) -> None:
    """
    Подписка на события peerDiscovery из py-libp2p.
    """

    def on_peer_discovery(peerinfo: PeerInfo) -> None:
        """
        Обработчик события обнаружения пира.

        ВАЖНО: любые исключения здесь ломают внутренний поток zeroconf,
        поэтому всё оборачиваем в try/except.
        """

        try:
            peer_dir.update_from_mdns(peerinfo)
        except Exception as exc:  # noqa: BLE001
            logger.error("Ошибка в on_peer_discovery: %s", exc)

    peerDiscovery.register_peer_discovered_handler(on_peer_discovery)


async def run(port: int) -> None:
    """
    Основная асинхронная функция:
    - инициализация БД;
    - запуск libp2p-хоста с mDNS;
    - запуск обработчиков входящих потоков и UI.
    """

    from libp2p.utils.address_validation import (
        find_free_port,
        get_available_interfaces,
    )

    db.init_db()

    if port <= 0:
        port = find_free_port()

    # Генерируем новый ключ; при желании можно читать из файла для постоянного peer_id.
    secret = secrets.token_bytes(32)
    key_pair = create_new_key_pair(secret)
    listen_addrs = get_available_interfaces(port)

    peer_dir = PeerDirectory()
    register_mdns(peer_dir)

    host = new_host(key_pair=key_pair, enable_mDNS=True)

    invite_send_channel, invite_recv_channel = trio.open_memory_channel(32)

    async with host.run(listen_addrs=listen_addrs), trio.open_nursery() as nursery:
        # Фоновая задача очистки peerstore
        nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)

        local_peer_id = str(host.get_id())

        # Обработчик входящих потоков нашего протокола
        async def stream_handler(stream: INetStream) -> None:
            nursery.start_soon(
                handle_chat_stream,
                stream,
                local_peer_id,
                invite_send_channel,
            )

        host.set_stream_handler(CHAT_PROTOCOL_ID, stream_handler)

        # Печатаем адреса для отладки
        print("Хост запущен. Слушаем адреса:")
        for addr in host.get_addrs():
            print(addr)

        # Задача обработки входящих приглашений
        nursery.start_soon(process_incoming_invites, host, local_peer_id, invite_recv_channel)
        # UI-цикл
        nursery.start_soon(ui_loop, host, peer_dir)

        # Ждём завершения UI (например, пользователь выбрал «Выход»)
        # После этого nursery будет корректно закрыт.


def main() -> None:
    description = """
    Hex.Team – простой CLI-чат поверх py-libp2p с mDNS и локальной SQLite.
    Запустите скрипт на нескольких устройствах в одной сети, и они найдут
    друг друга через mDNS. Через меню можно создавать чаты и приглашать
    в них других пользователей.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "-p",
        "--port",
        default=0,
        type=int,
        help="Порт для прослушивания (0 = выбрать автоматически)",
    )
    args = parser.parse_args()

    try:
        trio.run(run, args.port)
    except KeyboardInterrupt:
        print("\nВыход по Ctrl+C")


if __name__ == "__main__":
    main()

