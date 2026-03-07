#!/usr/bin/env python3
"""
Hex.Team – поиск устройств через mDNS + обмен сообщениями через pubsub (GossipSub).
Автоматическое подключение к найденным пирам.
"""

from __future__ import annotations

import argparse
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Dict, List, Set

import trio

from libp2p import new_host
from libp2p.abc import PeerInfo
from libp2p.crypto.secp256k1 import create_new_key_pair
from libp2p.custom_types import TProtocol
from libp2p.discovery.events.peerDiscovery import peerDiscovery
from libp2p.peer.id import ID
from libp2p.pubsub.gossipsub import GossipSub
from libp2p.pubsub.pubsub import Pubsub
from libp2p.stream_muxer.mplex.mplex import MPLEX_PROTOCOL_ID, Mplex
from libp2p.tools.async_service.trio_service import background_trio_service

# Конфигурация логирования
logging.basicConfig(level=logging.INFO)
logging.getLogger("multiaddr").setLevel(logging.WARNING)
logging.getLogger("libp2p").setLevel(logging.WARNING)
logger = logging.getLogger("hex_chat")
logger.setLevel(logging.INFO)

CHAT_TOPIC = "hex-chat"
GOSSIPSUB_PROTOCOL_ID = TProtocol("/meshsub/1.0.0")


@dataclass
class DiscoveredPeer:
    peer_id: str
    addr_str: str
    last_seen: float


class PeerDirectory:
    """
    Память об обнаруженных пирах.
    """

    def __init__(self) -> None:
        self._peers: Dict[str, DiscoveredPeer] = {}

    def update_from_mdns(self, peerinfo: PeerInfo) -> None:
        pid = str(peerinfo.peer_id)
        if peerinfo.addrs:
            try:
                addr_str = str(peerinfo.addrs[0])
            except Exception:
                addr_str = ""
        else:
            addr_str = ""
        now = time.time()
        peer = DiscoveredPeer(peer_id=pid, addr_str=addr_str, last_seen=now)
        self._peers[pid] = peer
        logger.info("Найден пир через mDNS: %s %s", pid, addr_str)

    def list_peers(self) -> List[DiscoveredPeer]:
        return sorted(self._peers.values(), key=lambda p: p.last_seen, reverse=True)


def register_mdns(peer_dir: PeerDirectory) -> None:
    """
    Подписка на события peerDiscovery из py-libp2p.
    """

    def on_peer_discovery(peerinfo: PeerInfo) -> None:
        try:
            peer_dir.update_from_mdns(peerinfo)
        except Exception as exc:
            logger.error("Ошибка в on_peer_discovery: %s", exc)

    peerDiscovery.register_peer_discovered_handler(on_peer_discovery)


async def receive_loop(subscription, termination_event):
    """Выводит полученные сообщения."""
    logger.debug("Starting receive loop")
    while not termination_event.is_set():
        try:
            message = await subscription.get()
            peer_id = ID(message.from_id).to_base58()
            print(f"\n[Сообщение от {peer_id[:8]}]: {message.data.decode('utf-8')}")
        except Exception:
            logger.exception("Error in receive loop")
            await trio.sleep(1)


async def publish_loop(pubsub, topic, termination_event):
    """Читает ввод с клавиатуры и публикует сообщения."""
    logger.debug("Starting publish loop...")
    print("\n--- Чат запущен. Введите сообщение (или 'quit' для выхода) ---")
    while not termination_event.is_set():
        try:
            message = await trio.to_thread.run_sync(input)
            if message.lower() == "quit":
                termination_event.set()
                break
            if message:
                await pubsub.publish(topic, message.encode())
                print(f"[Вы]: {message}")
        except Exception:
            logger.exception("Error in publish loop")
            await trio.sleep(1)


async def connect_to_new_peers(host, peer_dir, connected_peers: Set[str]):
    """
    Периодически проверяет список обнаруженных пиров и подключается к новым.
    """
    while True:
        for peer in peer_dir.list_peers():
            if peer.peer_id not in connected_peers:
                # Пытаемся подключиться
                try:
                    peer_id = ID.from_base58(peer.peer_id)
                    # Получаем адрес из сохранённой строки (упрощённо)
                    # В реальности нужно парсить multiaddr, но для примера используем просто адрес
                    # peer.addr_str может быть неполным, поэтому лучше использовать информацию из peerstore
                    # Но мы можем попробовать подключиться, используя адрес из обнаружения
                    # Более надёжный способ: взять адрес из peerstore, куда mDNS уже добавил пира
                    # Для простоты будем использовать peer.addr_str, если он есть
                    if peer.addr_str:
                        # Формируем полный multiaddr с peerID
                        full_addr = f"{peer.addr_str}/p2p/{peer.peer_id}"
                        from multiaddr import Multiaddr
                        maddr = Multiaddr(full_addr)
                        from libp2p.peer.peerinfo import info_from_p2p_addr
                        info = info_from_p2p_addr(maddr)
                        await host.connect(info)
                        connected_peers.add(peer.peer_id)
                        logger.info(f"Подключились к пиру {peer.peer_id[:20]}...")
                except Exception as e:
                    logger.debug(f"Не удалось подключиться к {peer.peer_id}: {e}")
        await trio.sleep(5)  # Проверяем каждые 5 секунд


async def monitor_loop(peer_dir: PeerDirectory) -> None:
    """
    Простой цикл для отображения найденных пиров.
    """
    print("\nПоиск устройств через mDNS...")
    print("Найденные пиры будут отображаться каждые 10 секунд")
    print("Нажмите Ctrl+C для выхода\n")

    while True:
        await trio.sleep(10)
        peers = peer_dir.list_peers()
        if not peers:
            print("Пиры пока не найдены. Убедитесь, что скрипт запущен на других устройствах.")
        else:
            print(f"\n--- Найденные устройства (всего: {len(peers)}) ---")
            for idx, p in enumerate(peers, start=1):
                ts_str = time.strftime("%H:%M:%S", time.localtime(p.last_seen))
                print(f"{idx}) Peer ID: {p.peer_id[:20]}... @ {p.addr_str} (last seen: {ts_str})")
            print("-" * 40)


async def run(port: int) -> None:
    """
    Основная асинхронная функция:
    - запуск libp2p-хоста с mDNS;
    - запуск pubsub (GossipSub);
    - мониторинг найденных пиров, автоматическое подключение и обмен сообщениями.
    """

    from libp2p.utils.address_validation import (
        find_free_port,
        get_available_interfaces,
    )

    if port <= 0:
        port = find_free_port()

    # Генерируем новый ключ
    secret = secrets.token_bytes(32)
    key_pair = create_new_key_pair(secret)
    listen_addrs = get_available_interfaces(port)

    peer_dir = PeerDirectory()
    register_mdns(peer_dir)

    # Создаём хост с поддержкой mplex и mDNS
    host = new_host(
        key_pair=key_pair,
        muxer_opt={MPLEX_PROTOCOL_ID: Mplex},
        enable_mDNS=True,
    )

    # Создаём GossipSub и Pubsub
    gossipsub = GossipSub(
        protocols=[GOSSIPSUB_PROTOCOL_ID],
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
    pubsub = Pubsub(host, gossipsub)

    termination_event = trio.Event()
    connected_peers: Set[str] = set()

    async with host.run(listen_addrs=listen_addrs), trio.open_nursery() as nursery:
        # Фоновая задача очистки peerstore
        nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)

        local_peer_id = str(host.get_id())
        print(f"Ваш Peer ID: {local_peer_id}")
        print("Хост запущен. Слушаем адреса:")
        for addr in host.get_addrs():
            print(f"  {addr}")

        # Запускаем pubsub сервисы
        async with background_trio_service(pubsub):
            async with background_trio_service(gossipsub):
                # Ждём готовности pubsub (не обязательно, но для порядку)
                await pubsub.wait_until_ready()

                # Подписываемся на топик чата
                print(f"Подписались на топик: {CHAT_TOPIC}")
                subscription = await pubsub.subscribe(CHAT_TOPIC)

                # Запускаем задачи:
                # 1. Мониторинг mDNS (отображение)
                nursery.start_soon(monitor_loop, peer_dir)
                # 2. Автоматическое подключение к новым пирам
                nursery.start_soon(connect_to_new_peers, host, peer_dir, connected_peers)
                # 3. Приём сообщений
                nursery.start_soon(receive_loop, subscription, termination_event)
                # 4. Отправка сообщений
                nursery.start_soon(publish_loop, pubsub, CHAT_TOPIC, termination_event)

                # Ждём сигнала завершения
                await termination_event.wait()

        # Отменяем все фоновые задачи при выходе
        nursery.cancel_scope.cancel()

    print("Завершение работы.")


def main() -> None:
    description = """
    Hex.Team – поиск устройств через mDNS + обмен сообщениями (GossipSub).
    Запустите скрипт на нескольких устройствах в одной сети.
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
        print("\nЗавершение работы")


if __name__ == "__main__":
    main()