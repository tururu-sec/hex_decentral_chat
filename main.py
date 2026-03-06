from kivy.app import App
from kivy.lang import Builder
from kivy.uix.screenmanager import ScreenManager, SlideTransition
from kivy.core.window import Window
from kivy.utils import platform

import os

# Размер окна для десктопа
if platform not in ('android', 'ios'):
    Window.size = (400, 750)
    Window.minimum_width = 360
    Window.minimum_height = 600

kv = [
    #'kv/theme.kv',
    'kv/components.kv',
    'kv/login.kv',
    'kv/chat_list.kv',
    #'kv/chat.kv',
    #'kv/profile.kv',
    
]


from screens.login_screen import LoginScreen
from screens.chat_list_screen import ChatListScreen
#from screens.chat_screen import ChatScreen
#from screens.profile_screen import ProfileScreen


class MessengerApp(App):
    title = "P2P messenger"
   
                

    def build(self):
        for kv_file in kv:
            if os.path.exists(kv_file):
                Builder.load_file(kv_file)

        sm = ScreenManager(transition=SlideTransition())
        sm.add_widget(LoginScreen(name='login' ))
        sm.add_widget(ChatListScreen(name='chat_list'))
        #sm.add_widget(ChatScreen(name='chat'))
        #sm.add_widget(ProfileScreen(name='profile'))
        return sm

if __name__ == '__main__':
    MessengerApp().run()
