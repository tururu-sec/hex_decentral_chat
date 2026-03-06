import sqlite3
import time
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

DB_PATH = Path(__file__).with_name("hex_chat.db")


def get_connection() -> sqlite3.Connection:
    """
    Open a connection to the local SQLite database.

    Uses row_factory=sqlite3.Row so we can access columns by name.
    """

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create all tables if they don't exist yet."""

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS peers (
                peer_id TEXT PRIMARY KEY,
                last_seen REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chats (
                chat_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_members (
                chat_id TEXT NOT NULL,
                peer_id TEXT NOT NULL,
                PRIMARY KEY (chat_id, peer_id),
                FOREIGN KEY (chat_id) REFERENCES chats (chat_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                sender_id TEXT NOT NULL,
                content TEXT NOT NULL,
                ts REAL NOT NULL,
                FOREIGN KEY (chat_id) REFERENCES chats (chat_id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def upsert_peer(peer_id: str) -> None:
    """Insert or update a peer's last_seen timestamp."""

    now = time.time()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO peers (peer_id, last_seen)
            VALUES (?, ?)
            ON CONFLICT(peer_id) DO UPDATE SET last_seen = excluded.last_seen;
            """,
            (peer_id, now),
        )
        conn.commit()
    finally:
        conn.close()


def list_peers() -> List[sqlite3.Row]:
    """Return all known peers ordered by last_seen descending."""

    conn = get_connection()
    try:
        cur = conn.execute(
            "SELECT peer_id, last_seen FROM peers ORDER BY last_seen DESC;"
        )
        return list(cur.fetchall())
    finally:
        conn.close()


def create_chat(chat_id: str, name: str, members: Iterable[str]) -> None:
    """
    Create a new chat with the given ID, name and initial members.

    This function is idempotent: if the chat already exists, members are merged.
    """

    ts = time.time()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR IGNORE INTO chats (chat_id, name, created_at)
            VALUES (?, ?, ?);
            """,
            (chat_id, name, ts),
        )
        cur.executemany(
            """
            INSERT OR IGNORE INTO chat_members (chat_id, peer_id)
            VALUES (?, ?);
            """,
            [(chat_id, m) for m in members],
        )
        conn.commit()
    finally:
        conn.close()


def add_chat_members(chat_id: str, members: Iterable[str]) -> None:
    """Add extra members to an existing chat."""

    conn = get_connection()
    try:
        conn.executemany(
            """
            INSERT OR IGNORE INTO chat_members (chat_id, peer_id)
            VALUES (?, ?);
            """,
            [(chat_id, m) for m in members],
        )
        conn.commit()
    finally:
        conn.close()


def list_chats() -> List[sqlite3.Row]:
    """Return all chats with basic info."""

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            SELECT c.chat_id, c.name, c.created_at,
                   GROUP_CONCAT(cm.peer_id, ',') AS members
            FROM chats c
            LEFT JOIN chat_members cm ON cm.chat_id = c.chat_id
            GROUP BY c.chat_id, c.name, c.created_at
            ORDER BY c.created_at DESC;
            """
        )
        return list(cur.fetchall())
    finally:
        conn.close()


def get_chat_members(chat_id: str) -> List[str]:
    """Return list of peer ids participating in a chat."""

    conn = get_connection()
    try:
        cur = conn.execute(
            "SELECT peer_id FROM chat_members WHERE chat_id = ? ORDER BY peer_id;",
            (chat_id,),
        )
        return [row["peer_id"] for row in cur.fetchall()]
    finally:
        conn.close()


def save_message(chat_id: str, sender_id: str, content: str, ts: Optional[float] = None) -> None:
    """Persist a single chat message."""

    if ts is None:
        ts = time.time()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO messages (chat_id, sender_id, content, ts)
            VALUES (?, ?, ?, ?);
            """,
            (chat_id, sender_id, content, ts),
        )
        conn.commit()
    finally:
        conn.close()


def list_messages(chat_id: str, limit: int = 50) -> List[sqlite3.Row]:
    """Return the last N messages from a chat."""

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            SELECT sender_id, content, ts
            FROM messages
            WHERE chat_id = ?
            ORDER BY ts DESC
            LIMIT ?;
            """,
            (chat_id, limit),
        )
        rows = list(cur.fetchall())
        # Return in chronological order
        rows.reverse()
        return rows
    finally:
        conn.close()


def chat_exists(chat_id: str) -> bool:
    """Check whether a chat with given ID exists."""

    conn = get_connection()
    try:
        cur = conn.execute(
            "SELECT 1 FROM chats WHERE chat_id = ? LIMIT 1;", (chat_id,)
        )
        return cur.fetchone() is not None
    finally:
        conn.close()

