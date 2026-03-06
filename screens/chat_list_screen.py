from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import *

class ChatItem(BoxLayout):
    username = StringProperty('')
    last_message = StringProperty('')
    subtitle = StringProperty('')
    last_time = StringProperty('')
    initials = StringProperty('AB')
    color_idx = NumericProperty(0)
    is_online = BooleanProperty(False)
    chat_id = StringProperty('')

    def on_touch_down(self,touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        sm = self.get_root_window().children[0]
        chat = sm.get_screen('chat')
        chat.chat_name      = self.username
        chat.chat_initials  = self.initials
        chat.chat_color_idx = self.color_idx
        chat.is_peer_online = self.is_online
        sm.current = 'chat'
        return True

class ChatListScreen(Screen):

    def on_enter(self):
        self._load_demo_chats()

    def _load_demo_chats(self):
        layout = self.ids.chat_list_layout
        layout.clear_widgets()

        chats = [
            dict(chat_id='1', username='Joshua Lawrence', initials='JL',
                 color_idx=0, is_online=True,
                 subtitle='',
                 last_message="Let's choose the first option",
                 last_time='Sun'),
            dict(chat_id='2', username='Joshua Lawrence', initials='JL',
                 color_idx=0, is_online=True,
                 subtitle='',
                 last_message="Let's choose the first option",
                 last_time='Sun'),
            dict(chat_id='3', username='Joshua Lawrence', initials='JL',
                 color_idx=0, is_online=False,
                 subtitle='',
                 last_message="Let's choose the first option",
                 last_time='Sun'),
            dict(chat_id='4', username='Joshua Lawrence', initials='JL',
                 color_idx=0, is_online=True,
                 subtitle='',
                 last_message="Let's choose the first option",
                 last_time='Sun'),
            dict(chat_id='5', username='Joshua Lawrence', initials='JL',
                 color_idx=0, is_online=False,
                 subtitle='',
                 last_message="Let's choose the first option",
                 last_time='Sun'),
            dict(chat_id='6', username='Pixsellz Team', initials='PT',
                 color_idx=4, is_online=False,
                 subtitle='Hasan Web',
                 last_message='GIF',
                 last_time='9/29'),
            dict(chat_id='7', username='Pixsellz Team', initials='PT',
                 color_idx=4, is_online=False,
                 subtitle='Hasan Web',
                 last_message='GIF',
                 last_time='9/29'),
        ]

        for c in chats:
            layout.add_widget(ChatItem(**c))

    def go_contacts(self):
        pass  # TODO: экран контактов

    def go_more(self):
        pass  # TODO: меню
