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

from hex_backend.constants import (
    EVENT_COMMON_MESSAGE,
    EVENT_CREATE,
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
        if ev == EVENT_MESSAGE:
            backend.save_message(data)
        elif ev == EVENT_CREATE:
            backend.create(data.get("pid", ""), data.get("add", ""))
            # print(f"\n  >>> СООБЩЕНИЕ УРРАРАРАРООАОА {data.get('peer_id', '')[:16]}... {data.get("content")} chat: {data.get("chat_id")} ")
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
        print("0) Создать чат")
        print("1) Показать найденные устройства")
        print("2) Показать найденные чаты")
        print("3) Отправить в чат")
        print("4) Получить сообщения")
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
                print("\nНайденные чаты:")
                for idx, p in enumerate(peers, start=1):
                    ts_str = time.strftime("%H:%M:%S", time.localtime(p["last_seen"]))
                    print(f"{idx}) PEER_ID: {p['peer_id']} @ {p['addr_str']} (last_seen={ts_str})")
        
        elif choice == "2":
            peers = backend.list_chats()
            if not peers:
                print("Пиры пока не найдены. Убедитесь, что скрипт запущен на других устройствах.")
            else:
                print("\nНайденные чаты:")
                for idx, p in enumerate(peers, start=1):
                    
                    print(f"{idx}) CHAT_ID: {p["chat_id"]}  COUNT_MEMBER: {p["count"]}")

        elif choice == "3":
            chat_id = input("Chat_id: ").strip()
            text = input("Сообщение в чат: ").strip()
            backend.send_message(chat_id, text)
        
        elif choice == "0":
            peer_id = input("peer_id: ").strip()
            
            backend.create_chat(peer_id)
        
        elif choice == "4":
            chat_id = input("Chat_id: ").strip()
            msgs = backend.get_messages(chat_id)
            for msg in msgs:
                logger.info(f"Текст: {msg.content}   Отправитель: {msg.sender_id} ")
            
        elif choice == "5":
            text = input("Сообщение в общий канал: ").strip()
            if text:
                try:
                    backend.publish_common(text)
                except Exception as e:
                    logger.error("Ошибка: %s", e)

        elif choice == "6":
            backend.stop()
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
    parser.add_argument(
        "-pass",
        "--password",
        default='',
        type=str,
        help="Пароль пользователя на основе которого вычисляется ключ",
    )
    parser.add_argument(
        "-user",
        "--username",
        default='user',
        type=str,
        help="Имя пользователя",
    )
    parser.add_argument(
        "-no-db",
        "--no-use-db",
        default=True,  #False
        type=bool,
        help="Запуск без сохранения в локальную SQLite-базу",
    )
    args = parser.parse_args()

    backend = HexChatBackend()
    try:
        backend.start(port=args.port, password=args.password, username=args.username, no_use_db=args.no_use_db)
        cli_loop(backend)
    except KeyboardInterrupt:
        print("\nВыход по Ctrl+C")
    except Exception as e:
        logger.exception("Ошибка: %s", e)
        raise


if __name__ == "__main__":
    main()
