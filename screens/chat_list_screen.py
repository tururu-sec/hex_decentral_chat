from kivy.uix.screenmanager import Screen
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.modalview import ModalView
from kivy.graphics import Color, RoundedRectangle
from kivy.properties import StringProperty, BooleanProperty, NumericProperty
from kivy.metrics import dp

from data.mock_data import (
    get_chat_list_items, GROUPS, CHATS, MESSAGES,
    _save_messages, _save_chats
)


class SystemMessage(Label):
    pass


class NewGroupButton(BoxLayout):
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        sm = self.get_root_window().children[0]
        sm.current = 'group_create'
        return True


class ChatItem(BoxLayout):
    username     = StringProperty('')
    last_message = StringProperty('')
    subtitle     = StringProperty('')
    last_time    = StringProperty('')
    initials     = StringProperty('AB')
    color_idx    = NumericProperty(0)
    is_online    = BooleanProperty(False)
    chat_id      = StringProperty('')
    contact_id   = StringProperty('')

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        sm = self.get_root_window().children[0]
        is_group = next((g for g in GROUPS if g['id'] == self.chat_id), None)
        if is_group:
            screen = sm.get_screen('group_chat')
            screen.chat_id        = self.chat_id
            screen.chat_name      = self.username
            screen.chat_initials  = self.initials
            screen.chat_color_idx = self.color_idx
            sm.current = 'group_chat'
        else:
            screen = sm.get_screen('chat')
            screen.chat_id        = self.chat_id
            screen.chat_name      = self.username
            screen.chat_initials  = self.initials
            screen.chat_color_idx = self.color_idx
            screen.is_peer_online = self.is_online
            sm.current = 'chat'
        return True


class ChatListScreen(Screen):

    def on_enter(self):
        self._load_chats()

    def _load_chats(self):
        layout = self.ids.chat_list_layout
        layout.clear_widgets()
        layout.add_widget(NewGroupButton())
        layout.add_widget(SystemMessage(text='Today'))
        for item in get_chat_list_items():
            layout.add_widget(ChatItem(
                chat_id      = item['chat_id'],
                contact_id   = item.get('contact_id', ''),
                username     = item['username'],
                initials     = item['initials'],
                color_idx    = item['color_idx'],
                is_online    = item['is_online'],
                subtitle     = item['subtitle'],
                last_message = item['last_message'],
                last_time    = item['last_time'],
            ))

    def edit_chat(self, chat_id):
        group = next((g for g in GROUPS if g['id'] == chat_id), None)
        current_name = group['name'] if group else ''

        modal = ModalView(
            size_hint=(0.88, None), height=dp(200),
            background_color=(0,0,0,0),
            overlay_color=(0,0,0,0.55),
        )
        root = BoxLayout(orientation='vertical')
        with root.canvas.before:
            Color(0.10,0.10,0.13,1)
            bg = RoundedRectangle(pos=root.pos, size=root.size, radius=[16]*4)
        root.bind(
            pos=lambda w,v: setattr(bg,'pos',v),
            size=lambda w,v: setattr(bg,'size',v),
        )

        # Заголовок
        header = BoxLayout(size_hint_y=None, height=dp(48), padding=[dp(16),0])
        with header.canvas.before:
            Color(0.13,0.13,0.16,1)
            hbg = RoundedRectangle(pos=header.pos, size=header.size, radius=[16,16,0,0])
        header.bind(
            pos=lambda w,v: setattr(hbg,'pos',v),
            size=lambda w,v: setattr(hbg,'size',v),
        )
        title = Label(
            text='Rename', font_size='15sp', bold=True,
            color=(0.95,0.95,0.97,1), halign='left', valign='middle',
        )
        title.bind(size=lambda w,v: setattr(w,'text_size',v))
        close = Button(
            text='✕', size_hint=(None,None), size=(dp(36),dp(36)),
            background_color=(0,0,0,0), background_normal='',
            color=(0.60,0.60,0.65,1), font_size='18sp',
        )
        close.bind(on_press=lambda x: modal.dismiss())
        header.add_widget(title)
        header.add_widget(close)

        # Форма
        form = BoxLayout(orientation='vertical',
                         padding=[dp(16),dp(10)], spacing=dp(10))
        name_in = TextInput(
            text=current_name,
            hint_text='New name',
            foreground_color=(0.95,0.95,0.97,1),
            background_color=(0.16,0.16,0.20,1),
            background_normal='', background_active='',
            cursor_color=(0.22,0.44,0.95,1),
            font_size='14sp', padding=[dp(12),dp(10)],
            multiline=False, size_hint_y=None, height=dp(42),
        )
        save_btn = Button(
            text='Save', font_size='14sp', bold=True,
            size_hint_y=None, height=dp(42),
            background_color=(0.22,0.44,0.95,1),
            background_normal='', color=(1,1,1,1),
        )

        def do_save(x):
            new_name = name_in.text.strip()
            if not new_name:
                return
            if group:
                group['name']     = new_name
                group['initials'] = new_name[:2].upper()
            _save_messages()
            modal.dismiss()
            self._load_chats()

        save_btn.bind(on_press=do_save)
        form.add_widget(name_in)
        form.add_widget(save_btn)
        root.add_widget(header)
        root.add_widget(form)
        modal.add_widget(root)
        modal.open()

    def delete_chat(self, chat_id):
        modal = ModalView(
            size_hint=(0.82, None), height=dp(160),
            background_color=(0,0,0,0),
            overlay_color=(0,0,0,0.55),
        )
        root = BoxLayout(orientation='vertical',
                         padding=dp(20), spacing=dp(12))
        with root.canvas.before:
            Color(0.10,0.10,0.13,1)
            bg = RoundedRectangle(pos=root.pos, size=root.size, radius=[16]*4)
        root.bind(
            pos=lambda w,v: setattr(bg,'pos',v),
            size=lambda w,v: setattr(bg,'size',v),
        )

        lbl = Label(
            text='Delete this chat?',
            font_size='15sp', bold=True,
            color=(0.95,0.95,0.97,1),
            size_hint_y=None, height=dp(36),
            halign='center', valign='middle',
        )
        lbl.bind(size=lambda w,v: setattr(w,'text_size',v))

        btns = BoxLayout(spacing=dp(12), size_hint_y=None, height=dp(44))
        cancel = Button(
            text='Cancel', font_size='14sp',
            background_color=(0.20,0.20,0.24,1),
            background_normal='', color=(0.95,0.95,0.97,1),
        )
        cancel.bind(on_press=lambda x: modal.dismiss())

        confirm = Button(
            text='Delete', font_size='14sp', bold=True,
            background_color=(0.82,0.20,0.20,1),
            background_normal='', color=(1,1,1,1),
        )

        def do_delete(x):
            CHATS[:] = [c for c in CHATS if c['id'] != chat_id]
            GROUPS[:] = [g for g in GROUPS if g['id'] != chat_id]
            if chat_id in MESSAGES:
                del MESSAGES[chat_id]
            _save_messages()
            _save_chats()
            modal.dismiss()
            self._load_chats()

        confirm.bind(on_press=do_delete)
        btns.add_widget(cancel)
        btns.add_widget(confirm)
        root.add_widget(lbl)
        root.add_widget(btns)
        modal.add_widget(root)
        modal.open()

    def go_contacts(self):
        self.manager.current = 'contacts'

    def go_more(self):
        pass