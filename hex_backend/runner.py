from __future__ import annotations

import queue
import secrets
import threading
import uuid
from typing import Optional

import trio
from libp2p import new_host
from libp2p.abc import PeerInfo
from libp2p.crypto.secp256k1 import create_new_key_pair
from libp2p.custom_types import TProtocol
from libp2p.peer.id import ID
from libp2p.tools.async_service.trio_service import background_trio_service

import hex_chat_db as db

from .constants import (
    CHAT_PROTOCOL_ID,
    COMMON_TOPIC,
    EVENT_COMMON_MESSAGE,
    EVENT_INVITE,
    EVENT_MESSAGE,
    EVENT_PEER_CONNECTED,
    logger,
)
from .invites import process_incoming_invites
from .mdns import register_mdns
from .peer_directory import PeerDirectory
from .protocol import handle_chat_stream, send_chat_message, send_invite, send_invite_accept

# GossipSub/Pubsub — опционально
try:
    from libp2p.pubsub.gossipsub import GossipSub
    from libp2p.pubsub.pubsub import Pubsub

    _GOSSIPSUB_AVAILABLE = True
except Exception:  # noqa: BLE001
    GossipSub = None  # type: ignore
    Pubsub = None  # type: ignore
    _GOSSIPSUB_AVAILABLE = False


def run_backend(
    port: int,
    command_queue: queue.Queue,
    event_queue: queue.Queue,
    key_pair=None,
    ready_event: Optional[threading.Event] = None,
) -> None:
    from libp2p.utils.address_validation import find_free_port, get_available_interfaces

    db.init_db()
    if port <= 0:
        port = find_free_port()
    if key_pair is None:
        secret = secrets.token_bytes(32)
        key_pair = create_new_key_pair(secret)

    listen_addrs = get_available_interfaces(port)
    peer_dir = PeerDirectory()
    host = new_host(key_pair=key_pair, enable_mDNS=True)
    register_mdns(peer_dir, host)
    invite_send_channel, invite_recv_channel = trio.open_memory_channel(32)

    def put_event(ev: str, data: dict) -> None:
        try:
            event_queue.put_nowait((ev, data))
        except queue.Full:
            logger.warning("Event queue full, dropping event %s", ev)

    async def _run() -> None:
        local_peer_id = str(host.get_id())

        async def stream_handler(stream) -> None:
            await handle_chat_stream(
                stream,
                local_peer_id,
                invite_send_channel,
                lambda m: put_event(EVENT_MESSAGE, m),
            )

        host.set_stream_handler(CHAT_PROTOCOL_ID, stream_handler)

        connected_peers: set[str] = set()

        async def connect_to_new_peers_loop() -> None:
            while True:
                await trio.sleep(2)
                for peer in peer_dir.list_peers():
                    if peer.peer_id in connected_peers:
                        continue
                    try:
                        pid = ID.from_base58(peer.peer_id)
                        addrs = host.get_peerstore().addrs(pid)
                        if addrs:
                            info = PeerInfo(pid, addrs)
                            await host.connect(info)
                            connected_peers.add(peer.peer_id)
                            put_event(EVENT_PEER_CONNECTED, {"peer_id": peer.peer_id})
                    except Exception as e:  # noqa: BLE001
                        logger.debug("connect to %s: %s", peer.peer_id[:16], e)

        async def common_receive_loop(subscription) -> None:
            while True:
                try:
                    message = await subscription.get()
                    peer_id = ID(message.from_id).to_base58()
                    text = message.data.decode("utf-8", errors="replace")
                    put_event(EVENT_COMMON_MESSAGE, {"from_peer": peer_id, "content": text})
                except trio.Cancelled:
                    break
                except Exception as e:  # noqa: BLE001
                    logger.debug("common_receive_loop: %s", e)
                    await trio.sleep(1)

        pubsub_for_commands = None
        gossipsub = None
        if _GOSSIPSUB_AVAILABLE and GossipSub is not None and Pubsub is not None:
            try:
                gossipsub = GossipSub(
                    protocols=[TProtocol("/meshsub/1.0.0")],
                    degree=3,
                    degree_low=2,
                    degree_high=4,
                    direct_peers=None,
                    time_to_live=60,
                    gossip_window=2,
                    gossip_history=5,
                    heartbeat_initial_delay=2.0,
                    heartbeat_interval=5,
                )
                pubsub_for_commands = Pubsub(host, gossipsub)
                logger.info("Общий канал (GossipSub) включён: топик %s", COMMON_TOPIC)
            except Exception as e:  # noqa: BLE001
                logger.warning("GossipSub не запущен: %s", e)
                pubsub_for_commands = None
                gossipsub = None

        async with host.run(listen_addrs=listen_addrs), trio.open_nursery() as nursery:
            nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)
            nursery.start_soon(
                process_incoming_invites,
                invite_recv_channel,
                lambda inv: put_event(EVENT_INVITE, inv),
            )
            nursery.start_soon(connect_to_new_peers_loop)

            if pubsub_for_commands is not None and gossipsub is not None:

                async def run_pubsub_common_channel() -> None:
                    async with background_trio_service(pubsub_for_commands):
                        async with background_trio_service(gossipsub):
                            await pubsub_for_commands.wait_until_ready()
                            sub = await pubsub_for_commands.subscribe(COMMON_TOPIC)
                            nursery.start_soon(common_receive_loop, sub)
                            await trio.sleep_forever()

                nursery.start_soon(run_pubsub_common_channel)

            async def process_commands(pubsub_obj=None) -> None:
                if ready_event:
                    await trio.to_thread.run_sync(ready_event.set)
                while True:
                    try:
                        cmd, args, kwargs, result_q = await trio.to_thread.run_sync(command_queue.get)
                    except trio.Cancelled:
                        break
                    try:
                        if cmd == "list_peers":
                            result_q.put(peer_dir.list_peers())
                        elif cmd == "list_chats":
                            result_q.put(db.list_chats())
                        elif cmd == "list_messages":
                            result_q.put(db.list_messages(*args, **kwargs))
                        elif cmd == "get_chat_members":
                            result_q.put(db.get_chat_members(*args, **kwargs))
                        elif cmd == "create_chat":
                            name, peer_ids = args[0], args[1]
                            chat_id = str(uuid.uuid4())
                            members = [local_peer_id] + list(peer_ids)
                            db.create_chat(chat_id, name, members=members)

                            async def send_all_invites() -> None:
                                async with trio.open_nursery() as inv_nursery:
                                    for pid in peer_ids:
                                        inv_nursery.start_soon(send_invite, host, pid, chat_id, name)

                            try:
                                await send_all_invites()
                            except Exception as e:  # noqa: BLE001
                                logger.error("Ошибка при отправке приглашений: %s", e)
                            result_q.put((chat_id, name))
                        elif cmd == "send_message":
                            chat_id, text = args[0], args[1]
                            members = db.get_chat_members(chat_id)
                            for peer_id in members:
                                if peer_id == local_peer_id:
                                    continue
                                try:
                                    await send_chat_message(host, chat_id, peer_id, text)
                                except Exception as e:  # noqa: BLE001
                                    logger.error("Не удалось отправить сообщение пиру %s: %s", peer_id, e)
                            db.save_message(chat_id, local_peer_id, text)
                            result_q.put(None)
                        elif cmd == "accept_invite":
                            chat_id, from_peer, chat_name = args[0], args[1], args[2]
                            db.create_chat(chat_id, chat_name, members=[local_peer_id, from_peer])
                            await send_invite_accept(host, from_peer, chat_id, chat_name)
                            result_q.put(None)
                        elif cmd == "get_peer_id":
                            result_q.put(local_peer_id)
                        elif cmd == "get_addrs":
                            result_q.put([str(a) for a in host.get_addrs()])
                        elif cmd == "publish_common":
                            text = args[0]
                            if pubsub_obj is not None:
                                await pubsub_obj.publish(COMMON_TOPIC, text.encode("utf-8"))
                                result_q.put(None)
                            else:
                                result_q.put(RuntimeError("Общий канал (GossipSub) не включён"))
                        else:
                            result_q.put(NotImplementedError(cmd))
                    except Exception as e:  # noqa: BLE001
                        logger.exception("Command %s failed: %s", cmd, e)
                        result_q.put(e)

            nursery.start_soon(process_commands, pubsub_for_commands)

    trio.run(_run)

