from __future__ import annotations

import queue
#import secrets
import secrets
import threading
import time
import uuid
from typing import Optional

import trio
from hex_backend.entities.chat import ChatList
from hex_backend.entities.user import User
from libp2p import new_host
from libp2p.abc import PeerInfo
from libp2p.crypto.secp256k1 import create_new_key_pair
from libp2p.custom_types import TProtocol
from libp2p.peer.id import ID
from libp2p.tools.async_service.trio_service import background_trio_service
from hex_backend.entities.message import Message

from libp2p.security.noise.transport import (
    PROTOCOL_ID as NOISE_PROTOCOL_ID,
    Transport as NoiseTransport,
)

from .constants import (
    CHAT_PROTOCOL_ID,
    COMMON_TOPIC,
    EVENT_COMMON_MESSAGE,
    EVENT_CREATE,
    EVENT_INVITE,
    EVENT_MESSAGE,
    EVENT_PEER_CONNECTED,
    logger,
)
from .mdns import register_mdns
from .entities.peer_directory import PeerDirectory
from .protocol import handle_chat_stream, send_chat_message, send_stop_message, send_create_message

from hashlib import sha256
from random import randbytes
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
    password: Optional[str] = '',
    username: Optional[str] = 'user',
    no_use_db: bool = False,
) -> None:
    from libp2p.utils.address_validation import find_free_port, get_available_interfaces

    if port <= 0:
        port = find_free_port()

    if key_pair is None:
        salt = 'kjnsdw4qJKdj4ilD7W92'
        secret = sha256()
        if password:
            secret.update((password+salt).encode(encoding="utf-8")) #secrets.token_bytes(32)
        else: 
            secret.update(randbytes(32))
        key_pair = create_new_key_pair(secret.digest())

    chat_list = ChatList()
    peer_list = PeerDirectory()

    listen_addrs = get_available_interfaces(port)
    # Create a Noise security transport
    noise_transport = NoiseTransport(
        # local_key_pair: The key pair used for libp2p identity and authentication
        libp2p_keypair=key_pair,
        # noise_privkey: The private key used for Noise protocol encryption
        noise_privkey=key_pair.private_key,
        # early_data: Optional data to send during the handshake
        # (None means no early data)
        early_data=None,
    )

    # Create a security options dictionary mapping protocol ID to transport
    security_options = {NOISE_PROTOCOL_ID: noise_transport}

    host = new_host(key_pair=key_pair, enable_mDNS=True, sec_opt=security_options)
    register_mdns(peer_list, chat_list, host)
    invite_send_channel, invite_recv_channel = trio.open_memory_channel(32)

    def put_event(ev: str, data: Message) -> None:
        try:
            event_queue.put_nowait((ev, data))
        except queue.Full:
            logger.warning("Event queue full, dropping event %s", ev)
    
    def put_del(peer_id) -> None:
        chat_list.delete(peer_id)
        peer_list.delete(peer_id)

    def put_create(ev, peer_id) -> None:
        peer = peer_list.get_peer(peer_id)
        data = {"pid": peer_id, "add": peer.addr_str}
        try:
            event_queue.put_nowait((ev, data))
        except queue.Full:
            logger.warning("Event queue full, dropping event %s", ev)
        

    async def _run() -> None:
        local_peer_id = str(host.get_id())

        user = User(username=username, peer_id=local_peer_id)

        async def stream_handler(stream) -> None:
            await handle_chat_stream(
                stream,
                local_peer_id,
                invite_send_channel,
                lambda m: put_event(EVENT_MESSAGE, m),
                lambda d: put_del(d),
                lambda c: put_create(EVENT_CREATE, c)
            )

        host.set_stream_handler(CHAT_PROTOCOL_ID, stream_handler)

        connected_peers: set[str] = set()

        async def connect_to_new_peers_loop() -> None:
            while True:
                await trio.sleep(2)
                for peer in peer_list.list_peers():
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
                        if cmd == "send_message":
                            chat_id = args[0]
                            text = args[1]
                            peers = chat_list.get_peers(chat_id)
                            msg = Message("chat_message", sender_id=local_peer_id, content=text, chat_id=chat_id, ts=time.time())
                            chat_list.save_message(msg.to_json())
                            for peer in peers:
            
                                await send_chat_message(host, chat_id=chat_id, to_peer_id=peer.peer_id, content=text)
                            result_q.put(None)
                        elif cmd == "list_chats":
                            result_q.put(chat_list.list_chats())
                        elif cmd == "list_peers":
                            result_q.put(peer_list.list_peers())
                        elif cmd == "save_message":
                            msg: Message = args[0]
                            chat_list.save_message(msg=msg)
                            result_q.put(None)
                        elif cmd == "get_peer_id":
                            result_q.put(local_peer_id)

                        elif cmd == "create":
                            pid = args[0]
                            add = args[1]
                            chat_list.create_chat(pid, add)
                            result_q.put(None)
                        elif cmd =="create_chat":
                            pid = args[0]
                            peer = peer_list.get_peer(pid)
                            chat_list.create_chat(peer.peer_id, peer.addr_str)
                            await send_create_message(host, pid)
                            result_q.put(None)
                        elif cmd == "get_messages":
                            chat_id = args[0]
                            msgs = chat_list.get_message(chat_id)
                            result_q.put(msgs)
                        elif cmd == "get_user":
                            result_q.put(user)
                        elif cmd == "stop":
                            peers = chat_list.get_peers("0")
                            for peer in peers:
                                await send_stop_message(host, chat_id="0", to_peer_id=peer.peer_id)
                            result_q.put(None)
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

