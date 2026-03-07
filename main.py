#!/usr/bin/env python3
"""
Hex.Team – CLI для P2P-чата поверх chat_backend (общий backend для Kivy и CLI).

Возможности:
- поиск устройств в локальной сети через mDNS;
- отображение найденных пиров, создание чатов, обмен сообщениями;
- входящие приглашения обрабатываются в консоли (y/n).

Для GUI (Kivy) используется тот же chat_backend; события приходят в event_queue.
"""

from __future__ import annotations

import argparse
import logging
import time
from typing import List

import hex_chat_db as db
from hex_backend.constants import (
    EVENT_COMMON_MESSAGE,
    EVENT_INVITE,
    EVENT_MESSAGE,
    EVENT_PEER_CONNECTED,
)
from hex_backend.backend import (
    HexChatBackend
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("hex_chat")
logger.setLevel(logging.INFO)
# Тише логи libp2p: неудачные TCP-подключения не сыпем в консоль
logging.getLogger("libp2p.transport.tcp.tcp").setLevel(logging.CRITICAL)
logging.getLogger("libp2p.network.swarm").setLevel(logging.WARNING)


def handle_events(backend: HexChatBackend) -> None:
    """Обработать накопившиеся события: приглашения (спросить пользователя) и сообщения (вывести)."""
    for ev, data in backend.poll_events():
        if ev == EVENT_INVITE:
            chat_id = data.get("chat_id", "")
            from_peer = data.get("from_peer", "")
            chat_name = data.get("chat_name", f"chat-{chat_id}")
            print("\n" + "=" * 60)
            print("*** НОВОЕ ПРИГЛАШЕНИЕ В ЧАТ ***")
            print(f"Пир {from_peer} приглашает вас в чат '{chat_name}' (id={chat_id[:8]}).")
            print("=" * 60 + "\n")
            answer = input("Принять? [y/N]: ").strip().lower()
            if answer == "y":
                try:
                    backend.accept_invite(chat_id, from_peer, chat_name)
                    print("Чат принят.")
                except Exception as e:
                    logger.error("Ошибка принятия приглашения: %s", e)
        elif ev == EVENT_MESSAGE:
            ts_str = time.strftime("%H:%M:%S", time.localtime(data.get("ts", time.time())))
            print(f"\n[{ts_str}] {data.get('from_peer', '')} @ {data.get('chat_id', '')[:6]}: {data.get('content', '')}")
        elif ev == EVENT_PEER_CONNECTED:
            print(f"\n  >>> Пир {data.get('peer_id', '')[:16]}... подключился")
        elif ev == EVENT_COMMON_MESSAGE:
            print(f"\n[Общий канал] {data.get('from_peer', '')[:16]}...: {data.get('content', '')}")


def cli_loop(backend: HexChatBackend) -> None:
    local_peer_id = backend.get_peer_id()
    print(f"Ваш peer_id: {local_peer_id}")
    print("mDNS включён, ожидание других узлов в локальной сети...\n")
    for addr in backend.get_addrs():
        print("Слушаем:", addr)

    while True:
        handle_events(backend)
        print("\n=== Hex.Team mDNS чат ===")
        print("1) Показать найденные устройства")
        print("2) Создать новый чат и пригласить пользователей")
        print("3) Показать существующие чаты")
        print("4) Открыть чат и отправить сообщение")
        print("5) Отправить в общий канал (все в сети)")
        print("6) Выход")

        choice = input("Выберите пункт: ").strip()
        if not choice:
            continue

        if choice == "1":
            peers = backend.list_peers()
            if not peers:
                print("Пиры пока не найдены. Убедитесь, что скрипт запущен на других устройствах.")
            else:
                print("\nНайденные устройства:")
                for idx, p in enumerate(peers, start=1):
                    ts_str = time.strftime("%H:%M:%S", time.localtime(p["last_seen"]))
                    print(f"{idx}) {p['peer_id']} @ {p['addr_str']} (last_seen={ts_str})")

        elif choice == "2":
            peers = backend.list_peers()
            if not peers:
                print("Нет доступных пиров. Подождите mDNS-обнаружения.")
                continue
            print("\nДоступные пиры:")
            for idx, p in enumerate(peers, start=1):
                print(f"{idx}) {p['peer_id']} @ {p['addr_str']}")
            raw_idx = input("Введите номера пиров через запятую (например, 1,2): ").strip()
            if not raw_idx:
                print("Ничего не выбрано.")
                continue
            try:
                indices = [int(x.strip()) for x in raw_idx.split(",") if x.strip()]
            except ValueError:
                print("Неверный формат номеров.")
                continue
            selected_ids: List[str] = []
            for i in indices:
                if 1 <= i <= len(peers):
                    selected_ids.append(peers[i - 1]["peer_id"])
            if not selected_ids:
                print("Не выбрано ни одного корректного пира.")
                continue
            chat_name = input("Название чата: ").strip() or "HexChat"
            try:
                chat_id, name = backend.create_chat(chat_name, selected_ids)
                print(f"Создан локальный чат '{name}' (id={chat_id[:8]}). Ожидаем подтверждения от приглашённых.")
            except Exception as e:
                logger.error("Ошибка создания чата: %s", e)

        elif choice == "3":
            chats = backend.list_chats()
            if not chats:
                print("Чатов пока нет.")
            else:
                print("\nЧаты:")
                for idx, row in enumerate(chats, start=1):
                    members = (row.get("members") or "").split(",") if row.get("members") else []
                    created = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row.get("created_at", 0)))
                    print(
                        f"{idx}) {row.get('name', '')} (id={row.get('chat_id', '')[:8]}), "
                        f"участники={len(members)}, создан={created}"
                    )

        elif choice == "4":
            chats = backend.list_chats()
            if not chats:
                print("Чатов пока нет.")
                continue
            print("\nЧаты:")
            for idx, row in enumerate(chats, start=1):
                print(f"{idx}) {row.get('name', '')} (id={row.get('chat_id', '')[:8]})")
            raw = input("Выберите чат по номеру: ").strip()
            try:
                idx = int(raw)
            except ValueError:
                print("Неверный номер.")
                continue
            if not (1 <= idx <= len(chats)):
                print("Номер вне диапазона.")
                continue
            chat_row = chats[idx - 1]
            chat_id = chat_row["chat_id"]
            name = chat_row["name"]
            print(f"Открыт чат '{name}' (id={chat_id[:8]}).")
            history = backend.list_messages(chat_id, limit=20)
            if history:
                print("\nПоследние сообщения:")
                for row in history:
                    ts_str = time.strftime("%H:%M:%S", time.localtime(row["ts"]))
                    print(f"[{ts_str}] {row['sender_id']}: {row['content']}")
            text = input("Введите текст сообщения (пусто — отмена): ").strip()
            if not text:
                print("Сообщение не отправлено.")
                continue
            try:
                backend.send_message(chat_id, text)
                print("Сообщение отправлено.")
            except Exception as e:
                logger.error("Ошибка отправки: %s", e)

        elif choice == "5":
            text = input("Сообщение в общий канал: ").strip()
            if text:
                try:
                    backend.publish_common(text)
                    print("Отправлено в общий канал.")
                except Exception as e:
                    logger.error("Ошибка: %s", e)

        elif choice == "6":
            print("Завершение работы...")
            return
        else:
            print("Неверный выбор (введите 1–6). Повторите.")


def main() -> None:
    description = """
    Hex.Team – CLI-чат поверх py-libp2p с mDNS и локальной SQLite.
    Общий backend (chat_backend) используется и для Kivy-приложения.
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

    backend = HexChatBackend()
    try:
        backend.start(port=args.port)
        cli_loop(backend)
    except KeyboardInterrupt:
        print("\nВыход по Ctrl+C")
    except Exception as e:
        logger.exception("Ошибка: %s", e)
        raise


if __name__ == "__main__":
    main()
