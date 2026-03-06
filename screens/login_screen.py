from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty

class LoginScreen(Screen):
    active_tab = StringProperty('login')

    def switch_tab(self, tab):
        self.active_tab = tab
        self.ids.error_label.text = ''

    def on_action_press(self):
        if self.active_tab == 'login':
            self._do_login()
        else:
            self.manager.current = 'chat_list'

    def _do_login(self):
        username = self.ids.username_input.text.strip()
        password = self.ids.password_input.text.strip()
        if not username or not password:
            self.ids.error_label.text = 'Please fill all fields'
            return
        # TODo реальная проверка
        self.manager.current = 'chat_list'

    def _do_register(self):
        name     = self.ids.display_name_input.text.strip()
        username = self.ids.username_input.text.strip()
        password = self.ids.password_input.text.strip()
        if not all([name, username, password]):
            self.ids.error_label.text = 'Please fill all fields'
            return
        if len(password) < 6:
            self.ids.error_label.text = 'Password must be at least 6 characters'
            return
        # TODo сохранение пользователя
        self.manager.current = 'chat_list'

    def on_enter(self):
        pass