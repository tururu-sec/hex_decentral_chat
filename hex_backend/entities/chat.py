
from mailbox import Message
import threading
import time
from typing import Dict, List
import uuid
from venv import logger

from .user import User
from hex_chat import DiscoveredPeer
from libp2p.peer.peerinfo import PeerInfo

chats = []

class ChatList:
    def __init__(self):
        self.chats: Dict[str, Chat] = {}
        self._lock = threading.Lock()
    
    def update_from_mdns(self, peerinfo: PeerInfo) -> None:
        logger.info("zalupa")
        pid = str(peerinfo.peer_id)
        addr_str = str(peerinfo.addrs[0]) if peerinfo.addrs else ""
        now = time.time()
        with self._lock:
            uu = str(uuid.uuid4())
            self.chats[uu] = Chat(uu, DiscoveredPeer(peer_id=pid, addr_str=addr_str, last_seen=now))
        logger.info("Найден пир через mDNS: %s %s", pid, addr_str)

    def list_chats(self) -> List[DiscoveredPeer]:
        with self._lock:
            return sorted(self.chats.values(), key=lambda x: x.peer.last_seen, reverse=True)
        
    def get_peers(self, chat_id):
        logger.info(self.chats.keys())
        with self._lock:
            return [self.chats[chat_id].peer.peer_id]

class Chat:
    def __init__(self, id, peer: DiscoveredPeer):
        self.id = id
        self.peer: DiscoveredPeer = peer
        self.messages: List[Message] = []

def discovered_chat_to_dict(c: Chat) -> dict:
    return {"chat_id": c.id, "peer_id": c.peer.peer_id, "addr_str": c.peer.addr_str, "last_seen": c.peer.last_seen}
