import uuid
import json
import os
import shutil
from datetime import datetime, timedelta

# Путь к файлу хранилища
DATA_DIR = os.path.expanduser('~/.p2p_messenger')
FILES_DIR = os.path.join(DATA_DIR, 'files')
os.makedirs(FILES_DIR, exist_ok=True)
MESSAGES_FILE = os.path.join(DATA_DIR, 'messages.json')
CHATS_FILE = os.path.join(DATA_DIR, 'chats.json')

os.makedirs(DATA_DIR, exist_ok=True)


ME = {
    'id': 'user_me',
    'name': 'Apollo',
    'username': '@apollo',
    'initials': 'AP',
    'color_idx': 0,
}

CONTACTS = [
    {'id': 'u1', 'name': 'Joshua Lawrence', 'username': '@joshua',
     'initials': 'JL', 'color_idx': 0, 'is_online': True},
    {'id': 'u2', 'name': 'Alice Johnson', 'username': '@alice',
     'initials': 'AJ', 'color_idx': 1, 'is_online': True},
    {'id': 'u3', 'name': 'Bob Smith', 'username': '@bob',
     'initials': 'BS', 'color_idx': 2, 'is_online': False},
    {'id': 'u4', 'name': 'Carol White', 'username': '@carol',
     'initials': 'CW', 'color_idx': 3, 'is_online': False},
    {'id': 'u5', 'name': 'David Brown', 'username': '@david',
     'initials': 'DB', 'color_idx': 4, 'is_online': True},
    {'id': 'pt', 'name': 'Pixsellz Team', 'username': '@pixsellz',
     'initials': 'PT', 'color_idx': 4, 'is_online': False},
]

GROUPS = [
    {'id': 'group_1', 'name': 'Pixsellz Team', 'initials': 'PT',
     'color_idx': 4, 'member_ids': ['u1', 'u2', 'u3', 'user_me'],
     'last_time': '9/29'},
]

# ─── Загрузка/сохранение ────────────────────

_now = datetime.now()

_DEFAULT_MESSAGES = {
    'chat_u1': [
        {'id': 'm1', 'text': "Let's choose the first option",
         'sender_id': 'u1',
         'time': (_now - timedelta(minutes=30)).strftime('%H:%M'),
         'is_mine': False, 'status': ''},
        {'id': 'm2', 'text': 'Sure, sounds good!',
         'sender_id': 'user_me',
         'time': (_now - timedelta(minutes=28)).strftime('%H:%M'),
         'is_mine': True, 'status': '✓✓'},
    ],
    'chat_u2': [
        {'id': 'm4', 'text': 'Hey! How are you?',
         'sender_id': 'u2',
         'time': (_now - timedelta(hours=2)).strftime('%H:%M'),
         'is_mine': False, 'status': ''},
        {'id': 'm5', 'text': "I'm good thanks!",
         'sender_id': 'user_me',
         'time': (_now - timedelta(hours=1)).strftime('%H:%M'),
         'is_mine': True, 'status': '✓✓'},
    ],
    'chat_u3': [
        {'id': 'm6', 'text': 'GIF', 'sender_id': 'u3',
         'time': '9:29', 'is_mine': False, 'status': ''},
    ],
    'chat_pt': [
        {'id': 'm7', 'text': 'Hasan Web', 'sender_id': 'pt',
         'time': '9:29', 'is_mine': False, 'status': ''},
        {'id': 'm8', 'text': 'GIF', 'sender_id': 'pt',
         'time': '9:29', 'is_mine': False, 'status': ''},
    ],
    'group_1': [
        {'id': 'gm1', 'text': 'Всем привет!', 'sender_id': 'u1',
         'time': '10:00', 'is_mine': False, 'status': ''},
        {'id': 'gm2', 'text': 'Привет!', 'sender_id': 'u2',
         'time': '10:01', 'is_mine': False, 'status': ''},
        {'id': 'gm3', 'text': 'Здарова всем', 'sender_id': 'user_me',
         'time': '10:02', 'is_mine': True, 'status': '✓✓'},
    ],
}

_DEFAULT_CHATS = [
    {'id': 'chat_u1', 'contact_id': 'u1', 'is_group': False, 'last_time': 'Sun'},
    {'id': 'chat_u2', 'contact_id': 'u2', 'is_group': False, 'last_time': 'Sun'},
    {'id': 'chat_u3', 'contact_id': 'u3', 'is_group': False, 'last_time': 'Sun'},
    {'id': 'chat_pt', 'contact_id': 'pt', 'is_group': False, 'last_time': '9/29'},
]


def _load_messages():
    if os.path.exists(MESSAGES_FILE):
        try:
            with open(MESSAGES_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return dict(_DEFAULT_MESSAGES)


def _save_messages():
    try:
        with open(MESSAGES_FILE, 'w', encoding='utf-8') as f:
            json.dump(MESSAGES, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f'[Storage] Save error: {e}')


def _load_chats():
    if os.path.exists(CHATS_FILE):
        try:
            with open(CHATS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return list(_DEFAULT_CHATS)


def _save_chats():
    try:
        with open(CHATS_FILE, 'w', encoding='utf-8') as f:
            json.dump(CHATS, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f'[Storage] Save chats error: {e}')


# Загружаем при старте
MESSAGES = _load_messages()
CHATS    = _load_chats()


# ─── Хелперы ────────────────────────────────

def get_contact(contact_id):
    return next((c for c in CONTACTS if c['id'] == contact_id), None)


def get_messages(chat_id):
    return list(MESSAGES.get(chat_id, []))

def save_file(src_path):
    """Копирует файл в хранилище, возвращает внутренний путь."""
    filename = os.path.basename(src_path)
    dst_path = os.path.join(FILES_DIR, filename)
    # Если файл с таким именем уже есть — добавляем uuid
    if os.path.exists(dst_path) and dst_path != src_path:
        name, ext = os.path.splitext(filename)
        dst_path = os.path.join(FILES_DIR, f'{name}_{str(uuid.uuid4())[:8]}{ext}')
    if src_path != dst_path:
        shutil.copy2(src_path, dst_path)
    return dst_path

def add_message(chat_id, text, is_mine=True):
    msgs = MESSAGES.setdefault(chat_id, [])
    now_str = datetime.now().strftime('%H:%M')

    # Проверка дубликата
    for m in msgs[-3:]:
        if m['text'] == text and m['time'] == now_str and m['is_mine'] == is_mine:
            return None

    msg = {
        'id': str(uuid.uuid4()),
        'text': text,
        'sender_id': ME['id'] if is_mine else 'unknown',
        'time': now_str,
        'is_mine': is_mine,
        'status': '✓' if is_mine else '',
    }
    msgs.append(msg)
    _save_messages()  # ← сохраняем сразу
    return msg


def get_last_message(chat_id):
    msgs = MESSAGES.get(chat_id, [])
    return msgs[-1] if msgs else None


def get_chat_list_items():

    items = []
    for chat in CHATS:
        contact = get_contact(chat['contact_id'])
        if not contact:
            continue
        last = get_last_message(chat['id'])
        items.append({
            'chat_id':      chat['id'],
            'contact_id':   chat['contact_id'],
            'username':     contact['name'],
            'initials':     contact['initials'],
            'color_idx':    contact['color_idx'],
            'is_online':    contact['is_online'],
            'subtitle':     '',
            'last_message': last['text'] if last else '',
            'last_time':    chat['last_time'],
        })
    for group in GROUPS:
        last = get_last_message(group['id'])
        items.append({
            'chat_id':      group['id'],
            'contact_id':   '',
            'username':     group['name'],
            'initials':     group['initials'],
            'color_idx':    group['color_idx'],
            'is_online':    False,
            'subtitle':     f"{len(group['member_ids'])} members",
            'last_message': last['text'] if last else '',
            'last_time':    group['last_time'],
        })
    return items


def create_group(name, member_ids):
    group_id = 'group_' + str(uuid.uuid4())[:8]
    GROUPS.append({
        'id':         group_id,
        'name':       name,
        'initials':   name[:2].upper(),
        'color_idx':  2,
        'member_ids': member_ids + ['user_me'],
        'last_time':  datetime.now().strftime('%H:%M'),
    })
    MESSAGES[group_id] = []
    _save_messages()
    return group_id