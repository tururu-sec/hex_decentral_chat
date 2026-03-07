from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.modalview import ModalView
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.properties import StringProperty, BooleanProperty, NumericProperty, ListProperty
from data.mock_data import CONTACTS, create_group


class SelectableContact(BoxLayout):
    contact_id  = StringProperty('')
    name        = StringProperty('')
    initials    = StringProperty('AB')
    color_idx   = NumericProperty(0)
    is_selected = BooleanProperty(False)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        self.is_selected = not self.is_selected
        return True


class GroupCreateScreen(Screen):
    selected_ids = ListProperty([])

    def on_enter(self):
        self._load_contacts()

    def _load_contacts(self):
        layout = self.ids.selectable_contacts_layout
        layout.clear_widgets()
        for c in CONTACTS:
            layout.add_widget(SelectableContact(
                contact_id=c['id'],
                name=c['name'],
                initials=c['initials'],
                color_idx=c['color_idx'],
            ))

    def create_group(self):
        name = self.ids.group_name_input.text.strip()
        if not name:
            self.ids.error_label.text = 'Enter group name'
            return

        layout = self.ids.selectable_contacts_layout
        selected = [w.contact_id for w in layout.children
                    if isinstance(w, SelectableContact) and w.is_selected]

        if not selected:
            self.ids.error_label.text = 'Select at least one contact'
            return

        group_id = create_group(name, selected)

        # Переходим в групповой чат
        sm = self.manager
        screen = sm.get_screen('group_chat')
        screen.chat_id    = group_id
        screen.chat_name  = name
        screen.chat_initials = name[:2].upper()
        screen.chat_color_idx = 2
        sm.current = 'group_chat'

    def go_back(self):
        self.manager.current = 'chat_list'