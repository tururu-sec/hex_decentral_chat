# Hex.Team – P2P-чат (py-libp2p + mDNS)

Децентрализованный чат в локальной сети: обнаружение устройств через mDNS, обмен сообщениями и групповые чаты без центрального сервера.

## Запуск

### CLI (консоль)

```bash
python main.py
# или с портом:
python main.py -p 9000
```

### Kivy (GUI)

```bash
pip install kivy
python hex_kivy_app.py
```

Один и тот же backend (`chat_backend.py`) используется и для CLI, и для Kivy: P2P-логика работает в фоновом потоке, UI только вызывает синхронный API и обрабатывает события из `event_queue`.

## Структура

| Файл | Назначение |
|------|------------|
| `chat_backend.py` | Общий backend: libp2p host в фоновом потоке, синхронный API, очередь событий для UI |
| `main.py` | CLI: меню и ввод с клавиатуры, использует `HexChatBackend` |
| `hex_kivy_app.py` | Пример Kivy-приложения: кнопки, списки пиров/чатов, уведомления о приглашениях и сообщениях |
| `hex_chat_db.py` | Локальная SQLite: пиры, чаты, участники, сообщения |
| `LIBP2P_FEATURES.md` | Что даёт libp2p из коробки (mDNS, UPnP, QUIC, relay и т.д.) |

## Зависимости

- Python 3.10+
- trio, multiaddr, py-libp2p (см. `py-libp2p/` или установка из репозитория)
- Для Kivy: `pip install kivy`

## Интеграция Kivy с backend

- Создать `HexChatBackend()`, вызвать `backend.start(port=0)`.
- Раз в интервал (например, 0.5 с) вызывать `backend.poll_events()` и обрабатывать `EVENT_INVITE` и `EVENT_MESSAGE`.
- Все действия UI (список пиров, создание чата, отправка сообщения, принятие приглашения) — через методы backend: `list_peers()`, `create_chat()`, `send_message()`, `accept_invite()` и т.д.

Подробнее про возможности libp2p — в [LIBP2P_FEATURES.md](LIBP2P_FEATURES.md).
