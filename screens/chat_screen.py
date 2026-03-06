from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, BooleanProperty, NumericProperty
from kivy.clock import Clock
from datetime import datetime


class MessageBubble(BoxLayout):
    message_text = StringProperty('')
    sender_name  = StringProperty('')
    time_str     = StringProperty('')
    is_mine      = BooleanProperty(False)
    status_icon  = StringProperty('✓')


class ChatScreen(Screen):
    chat_name      = StringProperty('Чат')
    chat_initials  = StringProperty('AB')
    chat_color_idx = NumericProperty(0)
    is_peer_online = BooleanProperty(False)

    def on_enter(self):
        self._load_demo_messages()

    def _load_demo_messages(self):
        layout = self.ids.messages_layout
        layout.clear_widgets()
        demo = [
            dict(message_text='Привет!', sender_name='Алиса',
                 time_str='12:30', is_mine=False, status_icon=''),
            dict(message_text='Привет, как дела?', sender_name='Я',
                 time_str='12:31', is_mine=True, status_icon='✓✓'),
            dict(message_text='Всё отлично!', sender_name='Алиса',
                 time_str='12:32', is_mine=False, status_icon=''),
        ]
        for d in demo:
            layout.add_widget(MessageBubble(**d))
        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.1)

    def send_message(self):
        text = self.ids.message_input.text.strip()
        if not text:
            return
        self.ids.messages_layout.add_widget(MessageBubble(
            message_text=text,
            sender_name='Я',
            time_str=datetime.now().strftime('%H:%M'),
            is_mine=True,
            status_icon='✓',
        ))
        self.ids.message_input.text = ''
        Clock.schedule_once(
            lambda dt: setattr(self.ids.messages_scroll, 'scroll_y', 0), 0.05)

    def go_back(self):
        self.manager.current = 'chat_list'