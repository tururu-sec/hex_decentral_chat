from __future__ import annotations

from typing import Callable

import trio


async def process_incoming_invites(
    invite_recv_channel: trio.MemoryReceiveChannel,
    invite_callback: Callable[[dict], None],
) -> None:
    """Кладёт входящие приглашения в callback (очередь событий для UI)."""
    async for invite in invite_recv_channel:
        chat_id = invite.get("chat_id")
        from_peer = invite.get("from_peer")
        chat_name = invite.get("chat_name", f"chat-{chat_id}")
        if not chat_id or not from_peer:
            continue
        invite_callback({"chat_id": chat_id, "from_peer": from_peer, "chat_name": chat_name})

