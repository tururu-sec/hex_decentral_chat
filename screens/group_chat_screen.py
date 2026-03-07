from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, Ellipse, RoundedRectangle
from kivy.properties import StringProperty, BooleanProperty, NumericProperty, ListProperty
from kivy.clock import Clock
from kivy.metrics import dp
from datetime import datetime
import uuid
import subprocess
import threading
import sys
from kivy.uix.image import Image as KivyImage
import os

from screens.chat_screen import MessageBubble
from data.mock_data import (
    get_messages, get_contact, MESSAGES, GROUPS, CHATS,
    _save_messages, _save_chats, add_message, save_file, CONTACTS, ME
)


def _icon_btn(source, size=44, bg=(0,0,0,0)):
    """Вспомогательная функция — кнопка с картинкой внутри."""
    btn = Button(
        size_hint=(None, None),
        size=(dp(size), dp(size)),
        pos_hint={'center_y': 0.5},
        background_color=bg,
        background_normal='',
        background_down='',
    )
    pad = dp(size * 0.18)
    img = KivyImage(
        source=source,
        size_hint=(None, None),
        size=(dp(size) - pad*2, dp(size) - pad*2),
        pos=(btn.x + pad, btn.y + pad),
        fit_mode='contain',
    )
    btn.bind(
        pos=lambda w, v, i=img, p=pad: setattr(i, 'pos', (v[0]+p, v[1]+p)),
        size=lambda w, v, i=img, p=pad: setattr(i, 'size', (v[0]-p*2, v[1]-p*2)),
    )
    btn.add_widget(img)
    return btn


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

        group = next((g for g in GROUPS if g['id'] == self.chat_id), None)
        if group:
            self.members = list(group['member_ids'])

        for msg in get_messages(self.chat_id):
            if msg['id'] in self._rendered_ids:
                continue
            self._rendered_ids.add(msg['id'])

            sender_name = ''
            if not msg['is_mine']:
                contact = get_contact(msg.get('sender_id', ''))
                sender_name = contact['name'] if contact else msg.get('sender_id', '')

            layout.add_widget(MessageBubble(
                msg_id       = msg['id'],
                message_text = msg.get('text', ''),
                image_path   = msg.get('image_path', ''),
                file_name    = msg.get('file_name', ''),
                file_path    = msg.get('file_path', ''),
                file_size    = msg.get('file_size', ''),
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
            image_path   = '', file_name='', file_path='', file_size='',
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
            result = subprocess.run(
                ['zenity', '--file-selection', '--title=Выбери файл',
                 '--file-filter=Изображения | *.png *.jpg *.jpeg *.gif *.webp',
                 '--file-filter=Все файлы | *.*'],
                capture_output=True, text=True
            )
            path = result.stdout.strip()
        except FileNotFoundError:
            try:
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

    def _send_file(self, path):
        stored_path = save_file(path)
        ext = os.path.splitext(path)[1].lower()
        is_image = ext in ('.png', '.jpg', '.jpeg', '.gif', '.webp')
        file_name = os.path.basename(path)
        file_size = self._human_size(os.path.getsize(stored_path))

        msg = {
            'id':         str(uuid.uuid4()),
            'text':       '',
            'image_path': stored_path if is_image else '',
            'file_name':  '' if is_image else file_name,
            'file_path':  stored_path,
            'file_size':  file_size,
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
            file_path    = msg['file_path'],
            file_size    = msg['file_size'],
            sender_name  = '',
            time_str     = msg['time'],
            is_mine      = True,
            status_icon  = '✓',
        ))
        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.05)

    def _human_size(self, size):
        for unit in ('B', 'KB', 'MB', 'GB'):
            if size < 1024:
                return f'{size:.1f} {unit}'
            size /= 1024
        return f'{size:.1f} GB'

    def show_members(self):
        group = next((g for g in GROUPS if g['id'] == self.chat_id), None)
        if not group:
            return

        colors = [
            (0.22,0.44,0.95,1),(0.55,0.23,0.73,1),(0.18,0.73,0.54,1),
            (0.82,0.30,0.24,1),(0.55,0.40,0.10,1),
        ]

        modal = ModalView(
            size_hint=(0.92, 0.88),
            background_color=(0,0,0,0),
            overlay_color=(0,0,0,0.55),
        )

        root_box = BoxLayout(orientation='vertical')
        with root_box.canvas.before:
            Color(0.10,0.10,0.13,1)
            bg = RoundedRectangle(pos=root_box.pos, size=root_box.size, radius=[16]*4)
        root_box.bind(
            pos=lambda w,v: setattr(bg,'pos',v),
            size=lambda w,v: setattr(bg,'size',v),
        )

        # ── Заголовок ──
        header = BoxLayout(
            size_hint_y=None, height=dp(110),
            orientation='vertical',
            padding=[dp(16),dp(10)], spacing=dp(6),
        )
        with header.canvas.before:
            Color(0.13,0.13,0.16,1)
            hbg = RoundedRectangle(pos=header.pos, size=header.size, radius=[16,16,0,0])
        header.bind(
            pos=lambda w,v: setattr(hbg,'pos',v),
            size=lambda w,v: setattr(hbg,'size',v),
        )

        top_row = BoxLayout(size_hint_y=None, height=dp(36))
        title_lbl = Label(
            text=f'{group["name"]}  •  {len(group["member_ids"])} members',
            font_size='14sp', bold=True,
            color=(0.95,0.95,0.97,1),
            halign='left', valign='middle',
        )
        title_lbl.bind(size=lambda w,v: setattr(w,'text_size',v))

        # Кнопка закрыть — redkrest.png
        close_btn = _icon_btn('assets/icons/redkrest.png', size=36)
        close_btn.bind(on_press=lambda x: modal.dismiss())

        top_row.add_widget(title_lbl)
        top_row.add_widget(close_btn)

        # Переименование
        rename_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        name_input = TextInput(
            text=group['name'],
            hint_text='Название группы',
            foreground_color=(0.95,0.95,0.97,1),
            background_color=(0.18,0.18,0.22,1),
            background_normal='', background_active='',
            cursor_color=(0.22,0.44,0.95,1),
            font_size='13sp',
            padding=[dp(10), dp(8)],
            multiline=False,
        )
        rename_btn = Button(
            text='✓', size_hint=(None,1), width=dp(44),
            background_color=(0.22,0.44,0.95,1),
            background_normal='',
            color=(1,1,1,1), font_size='18sp', bold=True,
        )
        def do_rename(x):
            new_name = name_input.text.strip()
            if not new_name:
                return
            group['name'] = new_name
            group['initials'] = new_name[:2].upper()
            self.chat_name = new_name
            self.chat_initials = new_name[:2].upper()
            title_lbl.text = f'{new_name}  •  {len(group["member_ids"])} members'
            _save_messages()
        rename_btn.bind(on_press=do_rename)
        rename_row.add_widget(name_input)
        rename_row.add_widget(rename_btn)

        header.add_widget(top_row)
        header.add_widget(rename_row)

        # ── Список участников ──
        scroll = ScrollView(do_scroll_x=False)
        members_box = BoxLayout(orientation='vertical', size_hint_y=None, spacing=0)
        members_box.bind(minimum_height=members_box.setter('height'))

        # ── Пикер добавления участника ──
        def show_add_picker(x):
            picker = ModalView(
                size_hint=(0.88,0.65),
                background_color=(0,0,0,0),
                overlay_color=(0,0,0,0.4),
            )
            pbox = BoxLayout(orientation='vertical')
            with pbox.canvas.before:
                Color(0.10,0.10,0.13,1)
                pbg = RoundedRectangle(pos=pbox.pos, size=pbox.size, radius=[16]*4)
            pbox.bind(
                pos=lambda w,v: setattr(pbg,'pos',v),
                size=lambda w,v: setattr(pbg,'size',v),
            )
            ph = BoxLayout(size_hint_y=None, height=dp(48), padding=[dp(16),0])
            with ph.canvas.before:
                Color(0.13,0.13,0.16,1)
                phbg = RoundedRectangle(pos=ph.pos, size=ph.size, radius=[16,16,0,0])
            ph.bind(
                pos=lambda w,v: setattr(phbg,'pos',v),
                size=lambda w,v: setattr(phbg,'size',v),
            )
            ph_lbl = Label(text='Add to group', font_size='14sp', bold=True,
                           color=(0.95,0.95,0.97,1), halign='left', valign='middle')
            ph_lbl.bind(size=lambda w,v: setattr(w,'text_size',v))
            ph_close = Button(text='✕', size_hint=(None,None), size=(dp(36),dp(36)),
                              background_color=(0,0,0,0), background_normal='',
                              color=(0.60,0.60,0.65,1), font_size='18sp')
            ph_close.bind(on_press=lambda x: picker.dismiss())
            ph.add_widget(ph_lbl)
            ph.add_widget(ph_close)

            pscroll = ScrollView(do_scroll_x=False)
            plist = BoxLayout(orientation='vertical', size_hint_y=None, spacing=0)
            plist.bind(minimum_height=plist.setter('height'))

            available = [c for c in CONTACTS if c['id'] not in group['member_ids']]
            for ci, c in enumerate(available):
                crow = BoxLayout(size_hint_y=None, height=dp(60),
                                 padding=[dp(16),dp(8)], spacing=dp(12))
                cav = Widget(size_hint=(None,None), size=(dp(40),dp(40)))
                cav.pos_hint = {'center_y': 0.5}
                with cav.canvas:
                    Color(*colors[ci % len(colors)])
                    cav._el = Ellipse(pos=cav.pos, size=cav.size)
                cav.bind(
                    pos=lambda w,v: setattr(w._el,'pos',v),
                    size=lambda w,v: setattr(w._el,'size',v),
                )
                cal = Label(text=c.get('initials','??'), font_size='13sp',
                            bold=True, color=(1,1,1,1),
                            halign='center', valign='middle')
                cal.bind(size=lambda w,v: setattr(w,'text_size',v))
                cal.pos = cav.pos; cal.size = cav.size
                cav.bind(
                    pos=lambda w,v,l=cal: setattr(l,'pos',v),
                    size=lambda w,v,l=cal: setattr(l,'size',v),
                )
                cav.add_widget(cal)
                cn_lbl = Label(text=c['name'], font_size='14sp', bold=True,
                               color=(0.95,0.95,0.97,1),
                               halign='left', valign='middle')
                cn_lbl.bind(size=lambda w,v: setattr(w,'text_size',v))
                cadd = Button(text='+ Add', font_size='12sp',
                              size_hint=(None,None), size=(dp(60),dp(32)),
                              background_color=(0.22,0.44,0.95,1),
                              background_normal='', color=(1,1,1,1))
                def do_add(x, mid=c['id']):
                    if mid not in group['member_ids']:
                        group['member_ids'].append(mid)
                    self.members = list(group['member_ids'])
                    title_lbl.text = f'{group["name"]}  •  {len(group["member_ids"])} members'
                    _save_messages()
                    picker.dismiss()
                    rebuild_members()
                cadd.bind(on_press=do_add)
                crow.add_widget(cav)
                crow.add_widget(cn_lbl)
                crow.add_widget(cadd)
                plist.add_widget(crow)

            if not available:
                plist.add_widget(Label(
                    text='Все контакты уже в группе',
                    font_size='13sp', color=(0.55,0.55,0.60,1),
                    size_hint_y=None, height=dp(60),
                ))

            pscroll.add_widget(plist)
            pbox.add_widget(ph)
            pbox.add_widget(pscroll)
            picker.add_widget(pbox)
            picker.open()

        def rebuild_members():
            members_box.clear_widgets()
            for i, member_id in enumerate(group['member_ids']):
                is_me = member_id == ME['id']
                contact = dict(ME) if is_me else get_contact(member_id)
                if not contact:
                    continue
                if is_me:
                    contact['is_online'] = True

                row = BoxLayout(
                    orientation='horizontal',
                    size_hint_y=None, height=dp(64),
                    padding=[dp(16),dp(8)], spacing=dp(12),
                )

                # Аватар
                av = Widget(size_hint=(None,None), size=(dp(44),dp(44)))
                av.pos_hint = {'center_y': 0.5}
                with av.canvas:
                    Color(*colors[i % len(colors)])
                    av._el = Ellipse(pos=av.pos, size=av.size)
                av.bind(
                    pos=lambda w,v: setattr(w._el,'pos',v),
                    size=lambda w,v: setattr(w._el,'size',v),
                )
                initials = contact.get('initials', contact['name'][:2].upper())
                al = Label(text=initials, font_size='14sp', bold=True,
                           color=(1,1,1,1), halign='center', valign='middle')
                al.bind(size=lambda w,v: setattr(w,'text_size',v))
                al.pos = av.pos; al.size = av.size
                av.bind(
                    pos=lambda w,v,l=al: setattr(l,'pos',v),
                    size=lambda w,v,l=al: setattr(l,'size',v),
                )
                av.add_widget(al)

                # Имя + статус онлайн
                info = BoxLayout(orientation='vertical', spacing=dp(2))
                name_lbl = Label(
                    text=contact['name'] + (' (you)' if is_me else ''),
                    font_size='14sp', bold=True,
                    color=(0.95,0.95,0.97,1), halign='left', valign='middle',
                )
                name_lbl.bind(size=lambda w,v: setattr(w,'text_size',v))
                online = contact.get('is_online', False)
                st_lbl = Label(
                    text='online' if online else 'offline',
                    font_size='12sp',
                    color=(0.18,0.80,0.44,1) if online else (0.50,0.50,0.55,1),
                    halign='left', valign='middle',
                )
                st_lbl.bind(size=lambda w,v: setattr(w,'text_size',v))
                info.add_widget(name_lbl)
                info.add_widget(st_lbl)

                row.add_widget(av)
                row.add_widget(info)

                if not is_me:
                    # Кнопка перейти в ЛС — иконка chat.png
                    dm_btn = _icon_btn(
                        'assets/icons/chat.png', size=44,
                        bg=(0.22,0.44,0.95,0.20),
                    )

                    def go_dm(x, cid=member_id, cname=contact['name'],
                              cinit=initials, cidx=i):
                        modal.dismiss()
                        sm = self.manager
                        chat_id = f'chat_{cid}'
                        existing = next((c for c in CHATS if c['id'] == chat_id), None)
                        if not existing:
                            CHATS.append({'id': chat_id, 'contact_id': cid,
                                          'is_group': False, 'last_time': 'now'})
                            MESSAGES[chat_id] = []
                            _save_chats()
                        screen = sm.get_screen('chat')
                        screen.chat_id        = chat_id
                        screen.chat_name      = cname
                        screen.chat_initials  = cinit
                        screen.chat_color_idx = cidx % 5
                        screen.is_peer_online = contact.get('is_online', False)
                        sm.current = 'chat'

                    dm_btn.bind(on_press=go_dm)

                    # Кнопка исключить — иконка delete.png
                    kick_btn = _icon_btn(
                        'assets/icons/delete.png', size=44,
                        bg=(0.82,0.20,0.20,0.20),
                    )

                    def do_kick(x, mid=member_id):
                        if mid in group['member_ids']:
                            group['member_ids'].remove(mid)
                        self.members = list(group['member_ids'])
                        title_lbl.text = f'{group["name"]}  •  {len(group["member_ids"])} members'
                        _save_messages()
                        rebuild_members()

                    kick_btn.bind(on_press=do_kick)

                    row.add_widget(dm_btn)
                    row.add_widget(kick_btn)

                else:
                    # Кнопка выйти из группы
                    leave_btn = Button(
                        text='Exit', font_size='12sp',
                        size_hint=(None,None), size=(dp(54),dp(36)),
                        pos_hint={'center_y': 0.5},
                        background_color=(0.82,0.20,0.20,0.20),
                        background_normal='', color=(0.90,0.30,0.30,1),
                    )
                    def do_leave(x):
                        if ME['id'] in group['member_ids']:
                            group['member_ids'].remove(ME['id'])
                        self.members = list(group['member_ids'])
                        _save_messages()
                        modal.dismiss()
                        self.manager.current = 'chat_list'
                    leave_btn.bind(on_press=do_leave)
                    row.add_widget(leave_btn)

                members_box.add_widget(row)

            # Кнопка добавить участника
            add_btn = Button(
                text='+ Add member',
                size_hint_y=None, height=dp(50),
                font_size='14sp', bold=True,
                background_color=(0.22,0.44,0.95,0.12),
                background_normal='', color=(0.22,0.44,0.95,1),
            )
            add_btn.bind(on_press=show_add_picker)
            members_box.add_widget(add_btn)

        rebuild_members()
        scroll.add_widget(members_box)
        root_box.add_widget(header)
        root_box.add_widget(scroll)
        modal.add_widget(root_box)
        modal.open()

    def go_back(self):
        self.manager.current = 'chat_list'