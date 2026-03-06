#!/usr/bin/env python3
"""
Hex.Team – упрощенная версия только для поиска устройств через mDNS.
"""

from __future__ import annotations

import argparse
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import trio

from libp2p import new_host
from libp2p.abc import PeerInfo
from libp2p.crypto.secp256k1 import create_new_key_pair
from libp2p.discovery.events.peerDiscovery import peerDiscovery

# Конфигурация логирования
logging.basicConfig(level=logging.INFO)
logging.getLogger("multiaddr").setLevel(logging.WARNING)
logging.getLogger("libp2p").setLevel(logging.WARNING)
logger = logging.getLogger("hex_chat")
logger.setLevel(logging.INFO)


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


async def monitor_loop(peer_dir: PeerDirectory) -> None:
    """
    Простой цикл для отображения найденных пиров.
    """
    print("Поиск устройств через mDNS...")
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
    - мониторинг найденных пиров.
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

    host = new_host(key_pair=key_pair, enable_mDNS=True)

    async with host.run(listen_addrs=listen_addrs), trio.open_nursery() as nursery:
        # Фоновая задача очистки peerstore
        nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)

        local_peer_id = str(host.get_id())
        print(f"Ваш Peer ID: {local_peer_id}")
        print("Хост запущен. Слушаем адреса:")
        for addr in host.get_addrs():
            print(f"  {addr}")

        # Запускаем мониторинг пиров
        nursery.start_soon(monitor_loop, peer_dir)


def main() -> None:
    description = """
    Hex.Team – упрощенная версия только для поиска устройств через mDNS.
    Запустите скрипт на нескольких устройствах в одной сети и наблюдайте,
    как они находят друг друга.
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
