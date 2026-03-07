from __future__ import annotations

import threading
import time
from typing import Dict, List

from libp2p.abc import PeerInfo

from ..constants import logger
from ..models import DiscoveredPeer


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
        # logger.info("Найден пир через mDNS: %s %s", pid, addr_str)

    def list_peers(self) -> List[DiscoveredPeer]:
        with self._lock:
            return sorted(self._peers.values(), key=lambda x: x.last_seen, reverse=True)
    
    def delete(self, peer_id):
        with self._lock:
            print(self._peers)
            del self._peers[peer_id]
    
    def get_peer(self, pid):
        with self._lock:
            return self._peers[pid]

