#!/usr/bin/env python3
"""
Hex.Team – публичный модуль backend P2P-чата.

Этот файл оставлен как стабильная точка импорта (для Kivy/CLI).
Вся реализация разнесена по логическим блокам в пакете `hex_backend`.
"""

from __future__ import annotations

from hex_backend.backend import HexChatBackend
from hex_backend.constants import (
    EVENT_COMMON_MESSAGE,
    EVENT_INVITE,
    EVENT_MESSAGE,
    EVENT_PEER_ADDED,
    EVENT_PEER_CONNECTED,
    EVENT_PEER_LEFT,
)

__all__ = [
    "HexChatBackend",
    "EVENT_PEER_ADDED",
    "EVENT_PEER_CONNECTED",
    "EVENT_PEER_LEFT",
    "EVENT_INVITE",
    "EVENT_MESSAGE",
    "EVENT_COMMON_MESSAGE",
]
