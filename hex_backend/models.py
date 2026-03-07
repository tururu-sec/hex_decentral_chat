from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DiscoveredPeer:
    peer_id: str
    addr_str: str
    last_seen: float


def discovered_peer_to_dict(p: DiscoveredPeer) -> dict:
    return {"peer_id": p.peer_id, "addr_str": p.addr_str, "last_seen": p.last_seen}


