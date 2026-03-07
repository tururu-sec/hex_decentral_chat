from __future__ import annotations

import logging

from libp2p.custom_types import TProtocol

logging.getLogger("multiaddr").setLevel(logging.WARNING)
logging.getLogger("libp2p").setLevel(logging.WARNING)
logging.getLogger("libp2p.transport.tcp.tcp").setLevel(logging.CRITICAL)
logging.getLogger("libp2p.network.swarm").setLevel(logging.WARNING)

logger = logging.getLogger("hex_chat.backend")
logger.setLevel(logging.INFO)

CHAT_PROTOCOL_ID = TProtocol("/hexteam/chat/1.0.0")
MAX_READ_LEN = 2**16

# Типы событий для UI (Kivy/CLI читают из event_queue)
EVENT_PEER_ADDED = "peer_added"
EVENT_PEER_CONNECTED = "peer_connected"
EVENT_PEER_LEFT = "peer_left"
EVENT_INVITE = "invite"
EVENT_MESSAGE = "message"
EVENT_CREATE = "create"
EVENT_COMMON_MESSAGE = "common_message"

# Общий канал (один топик для всех в сети)
COMMON_TOPIC = "hex-chat-common"

