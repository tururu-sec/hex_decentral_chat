from kivy.app import App
from kivy.clock import Clock
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.properties import ListProperty, StringProperty

from hex_backend.backend import HexChatBackend


backend = HexChatBackend()


class ChatsScreen(Screen):
    chats = ListProperty([])

    def on_pre_enter(self):
        self.load_chats()

    def load_chats(self):
        self.chats = backend.list_chats()

    def open_chat(self, chat_id):
        app = App.get_running_app()
        app.root.current = "chat"
        app.root.get_screen("chat").set_chat(chat_id)


class ChatScreen(Screen):
    messages = ListProperty([])
    chat_id = None

    def set_chat(self, chat_id):
        self.chat_id = chat_id
        self.load_messages()

    def load_messages(self):
        self.messages = backend.get_messages(self.chat_id)

    def send_message(self):
        text = self.ids.input.text
        if not text:
            return

        backend.send_message(self.chat_id, text)
        self.ids.input.text = ""
        self.load_messages()


class Root(ScreenManager):
    pass


class HexChatApp(App):

    def build(self):
        backend.start(username="user")
        Clock.schedule_interval(self.poll_backend, 0.5)
        return Root()

    def poll_backend(self, dt):
        events = backend.poll_events()

        for event in events:
            print("EVENT:", event)

            if event["type"] == "message":
                chat_screen = self.root.get_screen("chat")
                if chat_screen.chat_id == event["chat_id"]:
                    chat_screen.load_messages()


if __name__ == "__main__":
    HexChatApp().run()