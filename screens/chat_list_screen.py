from kivy.uix.screenmanager import Screen
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, BooleanProperty, NumericProperty
from data.mock_data import get_chat_list_items, GROUPS, CHATS, MESSAGES


class SystemMessage(Label):
    pass


class NewGroupButton(BoxLayout):
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        sm = self.get_root_window().children[0]
        sm.current = 'group_create'  # ← теперь ведёт на экран создания группы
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

        # Проверяем — групповой чат или личный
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

        # Кнопка нового чата/группы
        layout.add_widget(NewGroupButton())

        # Системная метка — дата
        layout.add_widget(SystemMessage(text='Today'))

        # Загружаем из мок-данных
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

    def go_contacts(self):
        self.manager.current = 'contacts'

    def go_more(self):
        pass