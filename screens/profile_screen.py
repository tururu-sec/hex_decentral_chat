from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty, NumericProperty


class ProfileScreen(Screen):
    display_name = StringProperty('Apollo')
    username     = StringProperty('@apollo')
    initials     = StringProperty('AP')
    color_idx    = NumericProperty(0)

    def save_profile(self):
        self.display_name = self.ids.display_name_input.text.strip()
        self.go_back()

    def logout(self):
        self.manager.current = 'login'

    def go_back(self):
        self.manager.current = 'chat_list'