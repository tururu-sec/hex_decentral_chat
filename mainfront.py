from kivy.app import App
from kivy.lang import Builder
from kivy.uix.screenmanager import ScreenManager, SlideTransition
from kivy.core.window import Window
from kivy.utils import platform

import os


# Размер окна для десктопа
if platform not in ('android', 'ios'):
    Window.size = (390, 844)
    Window.minimum_width = 360
    Window.minimum_height = 600

from kivy.core.text import LabelBase
LabelBase.register('emoji', '/usr/share/fonts/noto/NotoColorEmoji.ttf')


kv = [
    #'kv/theme.kv',
    'kv/components.kv',
    'kv/login.kv',
    'kv/chat_list.kv',
    'kv/chat.kv',
    'kv/contact.kv',
    'kv/group_create.kv',
    #'kv/profile.kv',
    
]


from screens.login_screen import LoginScreen
from screens.chat_list_screen import ChatListScreen,ChatItem
from screens.chat_screen import ChatScreen
from screens.group_chat_screen import GroupChatScreen
from screens.contacts_screen import ContactsScreen
from screens.group_create_screen import GroupCreateScreen, SelectableContact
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
        sm.add_widget(ChatScreen(name='chat'))
        sm.add_widget(ContactsScreen(name="contacts"))
        sm.add_widget(GroupChatScreen(name='group_chat'))
        sm.add_widget(GroupCreateScreen(name='group_create'))
        #sm.add_widget(ProfileScreen(name='profile'))
        
        return sm

if __name__ == '__main__':
    MessengerApp().run()
