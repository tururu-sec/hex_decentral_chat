from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, BooleanProperty, NumericProperty
from kivy.clock import Clock
from datetime import datetime
import uuid
import subprocess
import threading
import os
from data.mock_data import get_messages, add_message, get_contact, MESSAGES, _save_messages


class MessageBubble(BoxLayout):
    message_text = StringProperty('')
    sender_name  = StringProperty('')
    time_str     = StringProperty('')
    is_mine      = BooleanProperty(False)
    status_icon  = StringProperty('')
    msg_id       = StringProperty('')
    image_path   = StringProperty('')
    file_name    = StringProperty('')  # ← для не-картинок


class ChatScreen(Screen):
    chat_id        = StringProperty('')
    chat_name      = StringProperty('Чат')
    chat_initials  = StringProperty('AB')
    chat_color_idx = NumericProperty(0)
    is_peer_online = BooleanProperty(True)
    send_icon      = StringProperty('assets/icons/mic.png')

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

        contact_id = self.chat_id.replace('chat_', '')
        contact = get_contact(contact_id)

        for msg in get_messages(self.chat_id):
            if msg['id'] in self._rendered_ids:
                continue
            self._rendered_ids.add(msg['id'])

            sender_name = ''
            if not msg['is_mine'] and contact:
                sender_name = contact['name']

            layout.add_widget(MessageBubble(
                msg_id       = msg['id'],
                message_text = msg.get('text', ''),
                image_path   = msg.get('image_path', ''),
                sender_name  = sender_name,
                file_name    = msg.get('file_name', ''),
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
            file_name    = msg['file_name'],
            sender_name  = '',
            time_str     = msg['time'],
            is_mine      = True,
            status_icon  = '✓',
        ))
        self.ids.message_input.text = ''
        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.05)

    

    def attach_file(self):
        thread = threading.Thread(target=self._open_file_dialog)
        thread.daemon = True
        thread.start()

    def _open_file_dialog(self):
        

        try:
            # Пробуем zenity (GNOME/GTK)
            result = subprocess.run(
                ['zenity', '--file-selection',
                '--title=Выбери файл',
                '--file-filter=Изображения | *.png *.jpg *.jpeg *.gif *.webp',
                '--file-filter=Все файлы | *.*'],
                capture_output=True, text=True
            )
            path = result.stdout.strip()

        except FileNotFoundError:
            try:
                # Пробуем kdialog (KDE)
                result = subprocess.run(
                    ['kdialog', '--getopenfilename', '.'],
                    capture_output=True, text=True
                )
                path = result.stdout.strip()
            except FileNotFoundError:
                print('[FileChooser] Установи zenity: sudo pacman -S zenity')
                return

        if path and os.path.exists(path):
            Clock.schedule_once(lambda dt: self._send_file(path))

    def _on_file_selected(self, selection):
        if not selection:
            return
        Clock.schedule_once(lambda dt: self._send_file(selection[0]))

    def _send_file(self, path):
        import os
        # Определяем тип файла
        ext = os.path.splitext(path)[1].lower()
        is_image = ext in ('.png', '.jpg', '.jpeg', '.gif', '.webp')

        msg = {
            'id': str(uuid.uuid4()),
            'text': '' if is_image else os.path.basename(path),
            'image_path': path if is_image else '',
            'file_path': path if not is_image else '',
            'sender_id': 'user_me',
            'time': datetime.now().strftime('%H:%M'),
            'is_mine': True,
            'status': '✓',
        }
        MESSAGES.setdefault(self.chat_id, []).append(msg)
        _save_messages()

        if msg['id'] in self._rendered_ids:
            return
        self._rendered_ids.add(msg['id'])

        self.ids.messages_layout.add_widget(MessageBubble(
            msg_id       = msg['id'],
            message_text = msg['text'],
            image_path   = msg['image_path'],
            sender_name  = '',
            time_str     = msg['time'],
            is_mine      = True,
            status_icon  = '✓',
        ))
        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.05)

    def go_back(self):
        self.manager.current = 'chat_list'