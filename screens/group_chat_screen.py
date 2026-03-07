from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, BooleanProperty, NumericProperty, ListProperty
from kivy.clock import Clock
from datetime import datetime
import uuid
import os

from screens.chat_screen import MessageBubble
from data.mock_data import (
    get_messages, get_contact, MESSAGES, GROUPS,
    _save_messages, add_message
)


class GroupChatScreen(Screen):
    chat_id        = StringProperty('group_1')
    chat_name      = StringProperty('Group Chat')
    chat_initials  = StringProperty('GR')
    chat_color_idx = NumericProperty(2)
    send_icon      = StringProperty('assets/icons/mic.png')
    members        = ListProperty([])

    def on_enter(self):
        self._rendered_ids = set()
        self._load_messages()
        self.ids.message_input.bind(text=self._on_text_change)

    def _on_text_change(self, instance, value):
        self.send_icon = 'assets/icons/send.png' if value.strip() else 'assets/icons/mic.png'

    def _load_messages(self):
        layout = self.ids.messages_layout
        layout.clear_widgets()
        self._rendered_ids = set()

        # Загружаем участников группы
        group = next((g for g in GROUPS if g['id'] == self.chat_id), None)
        if group:
            self.members = group['member_ids']

        for msg in get_messages(self.chat_id):
            if msg['id'] in self._rendered_ids:
                continue
            self._rendered_ids.add(msg['id'])

            # Имя отправителя из контактов
            sender_name = ''
            if not msg['is_mine']:
                contact = get_contact(msg.get('sender_id', ''))
                sender_name = contact['name'] if contact else msg.get('sender_id', '')

            layout.add_widget(MessageBubble(
                msg_id       = msg['id'],
                message_text = msg.get('text', ''),
                image_path   = msg.get('image_path', ''),
                file_name    = msg.get('file_name', ''),
                sender_name  = sender_name,
                time_str     = msg['time'],
                is_mine      = msg['is_mine'],
                status_icon  = msg.get('status', ''),
            ))

        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.1)

    def send_message(self):
        text = self.ids.message_input.text.strip()
        if not text:
            return

        msg = add_message(self.chat_id, text, is_mine=True)
        if msg is None or msg['id'] in self._rendered_ids:
            return
        self._rendered_ids.add(msg['id'])

        self.ids.messages_layout.add_widget(MessageBubble(
            msg_id       = msg['id'],
            message_text = msg['text'],
            image_path   = '',
            file_name    = '',
            sender_name  = '',
            time_str     = msg['time'],
            is_mine      = True,
            status_icon  = '✓',
        ))
        self.ids.message_input.text = ''
        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.05)

    def attach_file(self):
        try:
            from plyer import filechooser
            filechooser.open_file(
                on_selection=self._on_file_selected,
                filters=[('Images & Files',
                    '*.png', '*.jpg', '*.jpeg', '*.gif',
                    '*.pdf', '*.zip', '*.mp4', '*.mp3',
                    '*.doc', '*.docx', '*.txt', '*.*')],
                multiple=False,
            )
        except Exception as e:
            print(f'[FileChooser] Error: {e}')

    def _on_file_selected(self, selection):
        if not selection:
            return
        Clock.schedule_once(lambda dt: self._send_file(selection[0]))

    def _send_file(self, path):
        ext = os.path.splitext(path)[1].lower()
        is_image = ext in ('.png', '.jpg', '.jpeg', '.gif', '.webp')
        file_name = os.path.basename(path)

        msg = {
            'id':         str(uuid.uuid4()),
            'text':       '',
            'image_path': path if is_image else '',
            'file_name':  '' if is_image else file_name,
            'file_path':  '' if is_image else path,
            'sender_id':  'user_me',
            'time':       datetime.now().strftime('%H:%M'),
            'is_mine':    True,
            'status':     '✓',
        }
        MESSAGES.setdefault(self.chat_id, []).append(msg)
        _save_messages()

        if msg['id'] in self._rendered_ids:
            return
        self._rendered_ids.add(msg['id'])

        self.ids.messages_layout.add_widget(MessageBubble(
            msg_id       = msg['id'],
            message_text = '',
            image_path   = msg['image_path'],
            file_name    = msg['file_name'],
            sender_name  = '',
            time_str     = msg['time'],
            is_mine      = True,
            status_icon  = '✓',
        ))
        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.05)

    def go_back(self):
        self.manager.current = 'chat_list'