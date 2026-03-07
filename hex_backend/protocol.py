from __future__ import annotations

import json
import time
from typing import Callable

import trio
from libp2p.network.stream.exceptions import StreamEOF
from libp2p.network.stream.net_stream import INetStream

import hex_chat_db as db

from .constants import CHAT_PROTOCOL_ID, MAX_READ_LEN, logger


async def handle_chat_stream(
    stream: INetStream,
    local_peer_id: str,
    invite_send_channel: trio.MemorySendChannel,
    message_callback: Callable[[dict], None],
) -> None:
    try:
        while True:
            try:
                raw = await stream.read(MAX_READ_LEN)
                await stream.close()
            except StreamEOF:
                break
            if not raw:
                logger.exception("iuh")
                break
            try:
                msg = json.loads(raw.decode("utf8"))
            except Exception as e:  # noqa: BLE001
                logger.warning("Не удалось распарсить входящее сообщение: %s", e)
                continue
            logger.info(msg)
            kind = msg.get("kind")
            if kind == "chat_message":
                chat_id = msg.get("chat_id")
                from_peer = msg.get("from_peer")
                content = msg.get("content", "")
                try:
                    ts = msg.get("ts", time.time())
                    ts = float(ts) if ts is not None else time.time()
                except (TypeError, ValueError):
                    ts = time.time()

                message_callback({"chat_id": chat_id, "from_peer": str(from_peer), "content": str(content), "ts": ts})
            
            else:
                logger.debug("Получено сообщение неизвестного типа: %s", msg)
    except Exception as e:  # noqa: BLE001
        logger.exception("Ошибка в handle_chat_stream: %s", e)
    finally:
        try:
            await stream.close()
        except Exception:  # noqa: BLE001
            pass


async def send_chat_message(host, chat_id: str, to_peer_id: str, content: str) -> None:
    from libp2p.peer.id import ID

    peer_id = ID.from_base58(to_peer_id)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {"kind": "chat_message", "chat_id": chat_id, "from_peer": str(host.get_id()), "content": content, "ts": time.time()}
    await stream.write(json.dumps(msg).encode("utf8"))


