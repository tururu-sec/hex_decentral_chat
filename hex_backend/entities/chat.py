
import threading
import time
from typing import Dict, List
import uuid
from venv import logger

from .user import User
from ..models import DiscoveredPeer
from .message import Message
from libp2p.peer.peerinfo import PeerInfo

chats = []

class Chat:
    def __init__(self, id):
        self.id = id
        self.peers: List[DiscoveredPeer] = []
        self.messages: List[Message] = []
        self._lock = threading.Lock()
    
    def add_peer(self, peer: DiscoveredPeer):
        with self._lock:
            self.peers.append(peer)

    def add_message(self, msg: Message):
        with self._lock:
            self.messages.append(msg)

def discovered_chat_to_dict(c: Chat) -> dict:
    return {"chat_id": c.id}


class ChatList:
    def __init__(self):
        self.chats: Dict[str, Chat] = {"0": Chat("0")}
        self._lock = threading.Lock()
    
    def update_from_mdns(self, peerinfo: PeerInfo) -> None:
        logger.info("zalupa")
        pid = str(peerinfo.peer_id)
        addr_str = str(peerinfo.addrs[0]) if peerinfo.addrs else ""
        now = time.time()
        with self._lock:
            # self.chats[pid] = Chat(pid)
            # self.chats[pid].add_peer(DiscoveredPeer(pid, addr_str, now))
            self.chats["0"].add_peer(DiscoveredPeer(pid, addr_str, now))
        logger.info("Найден пир через mDNS: %s %s", pid, addr_str)

    def list_chats(self) -> Dict[str, Chat]:
        with self._lock:
            return self.chats
    
    def create_chat(self, pid, addr_str):
        now = time.time()
        with self._lock:
            self.chats[pid] = Chat(pid)
            self.chats[pid].add_peer(DiscoveredPeer(pid, addr_str, now))

        
    def get_peers(self, chat_id):
        logger.info(self.chats.keys())
        with self._lock:
            return self.chats[chat_id].peers.copy()
    
    def save_message(self, msg: Message):
        message = Message.from_json(msg)
        with self._lock:
            self.chats[message.chat_id].add_message(message)
    
    def get_message(self, chat_id):
        with self._lock:
            return self.chats[chat_id].messages.copy()
    
    def delete(self, peer_id):
        with self._lock:
            print(self.chats["0"].peers)
            del self.chats[peer_id]
            x = 0
            for i in self.chats["0"].peers:
                x += 1
                if i.peer_id == peer_id:
                    break
            
            self.chats["0"].peers.pop(x-1)
            
    



