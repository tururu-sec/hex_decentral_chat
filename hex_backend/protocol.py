from __future__ import annotations

import json
import time
from typing import Callable

import trio
from libp2p.network.stream.exceptions import StreamEOF
from libp2p.network.stream.net_stream import INetStream

from hex_backend.entities.message import Message

from .constants import CHAT_PROTOCOL_ID, MAX_READ_LEN, logger

#import hex_backend.bitswap

async def handle_chat_stream(
    stream: INetStream,
    local_peer_id: str,
    invite_send_channel: trio.MemorySendChannel,
    message_callback: Callable[[dict], None],
    dell_callback: Callable[[dict], None],
    create_callback: Callable[[dict], None],
) -> None:
    try:
        while True:
            try:
                raw = await stream.read(MAX_READ_LEN)
                await stream.close()
            except StreamEOF:
                break
            if not raw:
                break
            try:
                msg = raw.decode("utf8")
            except Exception as e:  # noqa: BLE001
                logger.warning("Не удалось распарсить входящее сообщение: %s", e)
                continue
            logger.info(msg)

            message = Message.from_json(msg)
            if message.type == "chat_message":
                message_callback(msg)
            elif message.type=="stop":
                dell_callback(message.sender_id)
            elif message.type=="create":
                create_callback(message.sender_id)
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
    msg = Message("chat_message", chat_id=chat_id, sender_id=str(host.get_id()), content=content, ts=time.time())
    await stream.write(msg.to_json().encode("utf8"))


async def send_stop_message(host, chat_id: str, to_peer_id: str) -> None:
    from libp2p.peer.id import ID

    peer_id = ID.from_base58(to_peer_id)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = Message("stop", chat_id=chat_id, sender_id=str(host.get_id()), content="", ts=time.time())
    await stream.write(msg.to_json().encode("utf8"))


async def send_create_message(host, to_peer_id: str) -> None:
    from libp2p.peer.id import ID

    peer_id = ID.from_base58(to_peer_id)
    stream = await host.new_stream(peer_id, [CHAT_PROTOCOL_ID])
    msg = Message("create", chat_id="0", sender_id=str(host.get_id()), content="", ts=time.time())
    await stream.write(msg.to_json().encode("utf8"))

# def send_file(file_path: str, port: int = 0) -> None:
#     """
#     Поднять на порту слушатель. через существующий чат передать данные для подключения 
    
#     Отправить 
#     provider_addr, root_cid, listen_addrs = send_file("file.txt", 7777)
#     output_dir = input(...)
#     put_file(provider_addr, root_cid, output_dir, listen_addrs)
#     """
#     trio.run(hex_backend.bitswap.run_provider, file_path, port) #-> [provider_addr, root_cid, listen_addrs]
    
#     #content = f"===#= {provider_addr}:{root_cid}:{listen_addrs} =#==="
#     #send_chat_message(host, chat_id, to_peer_id, content=content)
#     return None

    
# def put_file(  
#     provider_multiaddr_str: str,
#     root_cid_input: str,
#     output_dir: str = "/tmp",
#     port: int = 0,
#     ):

#     trio.run(hex_backend.bitswap.run_client, provider_multiaddr_str, root_cid_input, output_dir, port)
