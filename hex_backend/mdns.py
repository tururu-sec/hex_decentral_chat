from __future__ import annotations

from hex_backend.entities.chat import ChatList
from hex_backend.entities.peer_directory import PeerDirectory

from libp2p.abc import PeerInfo
from libp2p.discovery.events.peerDiscovery import peerDiscovery

from .constants import logger



def register_mdns(peer_dir: PeerDirectory, chat_list: ChatList, host=None) -> None:
    """Регистрация обработчика mDNS.

    Если передан host — добавляем адреса в peerstore с TTL 10 с.
    Иначе при отправке будет «No known addresses» (встроенный mDNS ставит TTL=10 с).
    """

    def on_peer_discovery(peerinfo: PeerInfo) -> None:
        try:
            peer_dir.update_from_mdns(peerinfo)
            chat_list.update_from_mdns(peerinfo)
            logger.info(chat_list.chats)
            if host is not None and peerinfo.addrs:
                try:
                    host.get_peerstore().add_addrs(peerinfo.peer_id, peerinfo.addrs, 600)
                except Exception as e:  # noqa: BLE001
                    logger.debug("peerstore.add_addrs: %s", e)
        except Exception as exc:  # noqa: BLE001
            logger.error("Ошибка в on_peer_discovery: %s", exc)

    peerDiscovery.register_peer_discovered_handler(on_peer_discovery)

