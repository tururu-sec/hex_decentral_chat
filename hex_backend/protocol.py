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
            except StreamEOF:
                break
            if not raw:
                break
            try:
                msg = json.loads(raw.decode("utf8"))
            except Exception as e:  # noqa: BLE001
                logger.warning("Не удалось распарсить входящее сообщение: %s", e)
                continue

            kind = msg.get("kind")
            if kind == "invite":
                await invite_send_channel.send(msg)
            elif kind == "invite_accept":
                chat_id = msg.get("chat_id")
                from_peer = msg.get("from_peer")
                chat_name = msg.get("chat_name", f"chat-{chat_id}")
                if chat_id and from_peer:
                    if db.chat_exists(chat_id):
                        db.add_chat_members(chat_id, [from_peer])
                    else:
                        db.create_chat(chat_id, chat_name, members=[local_peer_id, from_peer])
                    logger.info("Пир %s принял приглашение в чат %s", from_peer, chat_id)
            elif kind == "chat_message":
                chat_id = msg.get("chat_id")
                from_peer = msg.get("from_peer")
                content = msg.get("content", "")
                try:
                    ts = msg.get("ts", time.time())
                    ts = float(ts) if ts is not None else time.time()
                except (TypeError, ValueError):
                    ts = time.time()
                if chat_id and from_peer is not None and content is not None:
                    if not db.chat_exists(chat_id):
                        db.create_chat(chat_id, f"chat-{chat_id[:6]}", members=[local_peer_id, str(from_peer)])
                    db.save_message(chat_id, str(from_peer), str(content), ts=ts)
                    try:
                        message_callback({"chat_id": chat_id, "from_peer": str(from_peer), "content": str(content), "ts": ts})
                    except Exception as cb_err:  # noqa: BLE001
                        logger.warning("message_callback: %s", cb_err)
            else:
                logger.debug("Получено сообщение неизвестного типа: %s", msg)
    except Exception as e:  # noqa: BLE001
        logger.exception("Ошибка в handle_chat_stream: %s", e)
    finally:
        try:
            await stream.close()
        except Exception:  # noqa: BLE001
            pass


async def send_invite(host, peer_id_str: str, chat_id: str, chat_name: str) -> None:
    from libp2p.peer.id import ID

    peer_id = ID.from_base58(peer_id_str)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {"kind": "invite", "chat_id": chat_id, "chat_name": chat_name, "from_peer": str(host.get_id())}
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()
    logger.info("Отправлено приглашение в чат %s пиру %s", chat_id, peer_id_str)


async def send_invite_accept(host, peer_id_str: str, chat_id: str, chat_name: str) -> None:
    from libp2p.peer.id import ID

    peer_id = ID.from_base58(peer_id_str)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {"kind": "invite_accept", "chat_id": chat_id, "chat_name": chat_name, "from_peer": str(host.get_id())}
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()
    logger.info("Отправлено подтверждение приглашения в чат %s пиру %s", chat_id, peer_id_str)


async def send_chat_message(host, chat_id: str, to_peer_id: str, content: str) -> None:
    from libp2p.peer.id import ID

    peer_id = ID.from_base58(to_peer_id)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = {"kind": "chat_message", "chat_id": chat_id, "from_peer": str(host.get_id()), "content": content, "ts": time.time()}
    await stream.write(json.dumps(msg).encode("utf8"))
    await stream.close()

