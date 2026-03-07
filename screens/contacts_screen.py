from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.modalview import ModalView
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.properties import StringProperty, BooleanProperty, NumericProperty
from kivy.clock import Clock
from data.mock_data import CONTACTS, CHATS, MESSAGES, create_group


class AddContactDialog(ModalView):
    def __init__(self, on_save=None, contact=None, **kwargs):
        super().__init__(**kwargs)
        self.on_save_cb = on_save
        self.contact = contact
        self.size_hint = (0.85, None)
        self.height = 280
        self.background_color = (0, 0, 0, 0.7)

        root = BoxLayout(orientation='vertical', padding=20, spacing=12)
        root.canvas.before.add(__import__('kivy.graphics', fromlist=['Color']).Color(0.10, 0.10, 0.14, 1))
        from kivy.graphics import Color, RoundedRectangle
        with root.canvas.before:
            Color(0.10, 0.10, 0.14, 1)
            self._rect = RoundedRectangle(pos=root.pos, size=root.size, radius=[16])
        root.bind(pos=lambda *a: setattr(self._rect, 'pos', root.pos),
                  size=lambda *a: setattr(self._rect, 'size', root.size))

        title = Label(
            text='Edit Contact' if contact else 'New Contact',
            font_size='17sp', bold=True,
            color=(0.95, 0.95, 0.97, 1),
            size_hint_y=None, height=36,
        )

        self.name_input = TextInput(
            hint_text='Name',
            text=contact['name'] if contact else '',
            hint_text_color=(0.5, 0.5, 0.55, 1),
            foreground_color=(0.95, 0.95, 0.97, 1),
            background_color=(0.18, 0.18, 0.22, 1),
            background_normal='',
            cursor_color=(0.22, 0.44, 0.95, 1),
            font_size='15sp',
            multiline=False,
            size_hint_y=None, height=44,
        )

        self.username_input = TextInput(
            hint_text='Username (@)',
            text=contact['username'] if contact else '',
            hint_text_color=(0.5, 0.5, 0.55, 1),
            foreground_color=(0.95, 0.95, 0.97, 1),
            background_color=(0.18, 0.18, 0.22, 1),
            background_normal='',
            cursor_color=(0.22, 0.44, 0.95, 1),
            font_size='15sp',
            multiline=False,
            size_hint_y=None, height=44,
        )

        btns = BoxLayout(size_hint_y=None, height=44, spacing=10)
        cancel_btn = Button(
            text='Cancel',
            background_color=(0.20, 0.20, 0.25, 1),
            background_normal='',
            color=(0.95, 0.95, 0.97, 1),
            font_size='14sp',
        )
        save_btn = Button(
            text='Save',
            background_color=(0.22, 0.44, 0.95, 1),
            background_normal='',
            color=(1, 1, 1, 1),
            font_size='14sp',
            bold=True,
        )
        cancel_btn.bind(on_press=lambda x: self.dismiss())
        save_btn.bind(on_press=self._save)
        btns.add_widget(cancel_btn)
        btns.add_widget(save_btn)

        root.add_widget(title)
        root.add_widget(self.name_input)
        root.add_widget(self.username_input)
        root.add_widget(btns)
        self.add_widget(root)

    def _save(self, *a):
        name = self.name_input.text.strip()
        username = self.username_input.text.strip()
        if not name:
            return
        if not username.startswith('@'):
            username = '@' + username
        if self.on_save_cb:
            self.on_save_cb(name, username)
        self.dismiss()


class ContactItem(BoxLayout):
    contact_id    = StringProperty('')
    name          = StringProperty('')
    username      = StringProperty('')
    initials      = StringProperty('AB')
    color_idx     = NumericProperty(0)
    is_online     = BooleanProperty(False)
    is_selected   = BooleanProperty(False)
    select_mode   = BooleanProperty(False)
    _press_clock  = None

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        self._press_clock = Clock.schedule_once(self._on_long_press, 0.5)
        return True

    def on_touch_up(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_up(touch)
        if self._press_clock:
            self._press_clock.cancel()
            self._press_clock = None
            self._on_tap()
        return True

    def _on_tap(self):
        if self.select_mode:
            self.is_selected = not self.is_selected
            return
        # Открыть чат
        chat_id = f'chat_{self.contact_id}'
        existing = next((c for c in CHATS if c['id'] == chat_id), None)
        if not existing:
            CHATS.append({'id': chat_id, 'contact_id': self.contact_id,
                          'is_group': False, 'last_time': 'now'})
            MESSAGES[chat_id] = []
        sm = self.get_root_window().children[0]
        screen = sm.get_screen('chat')
        screen.chat_id        = chat_id
        screen.chat_name      = self.name
        screen.chat_initials  = self.initials
        screen.chat_color_idx = self.color_idx
        screen.is_peer_online = self.is_online
        sm.current = 'chat'

    def _on_long_press(self, dt):
        self._press_clock = None
        # Показать меню редактирования
        screen = self.get_root_window().children[0].get_screen('contacts')
        screen.show_contact_menu(self.contact_id)


class ContactsScreen(Screen):

    def on_enter(self):
        self._select_mode = False
        self._load_contacts()

    def _load_contacts(self):
        layout = self.ids.contacts_layout
        layout.clear_widgets()
        for c in CONTACTS:
            item = ContactItem(
                contact_id=c['id'],
                name=c['name'],
                username=c['username'],
                initials=c['initials'],
                color_idx=c['color_idx'],
                is_online=c['is_online'],
            )
            layout.add_widget(item)

    def add_contact(self):
        def save(name, username):
            import uuid
            new_id = 'u' + str(uuid.uuid4())[:6]
            initials = ''.join(p[0].upper() for p in name.split()[:2])
            CONTACTS.append({
                'id': new_id, 'name': name, 'username': username,
                'initials': initials, 'color_idx': len(CONTACTS) % 5,
                'is_online': False,
            })
            self._load_contacts()
        AddContactDialog(on_save=save).open()

    def show_contact_menu(self, contact_id):
        contact = next((c for c in CONTACTS if c['id'] == contact_id), None)
        if not contact:
            return

        menu = ModalView(size_hint=(0.8, None), height=160,
                         background_color=(0, 0, 0, 0.6))
        box = BoxLayout(orientation='vertical', padding=12, spacing=8)

        from kivy.graphics import Color, RoundedRectangle
        with box.canvas.before:
            Color(0.10, 0.10, 0.14, 1)
            rect = RoundedRectangle(pos=box.pos, size=box.size, radius=[16])
        box.bind(pos=lambda *a: setattr(rect, 'pos', box.pos),
                 size=lambda *a: setattr(rect, 'size', box.size))

        edit_btn = Button(
            text='Edit', background_color=(0.18, 0.18, 0.22, 1),
            background_normal='', color=(0.95, 0.95, 0.97, 1),
            size_hint_y=None, height=44,
        )
        del_btn = Button(
            text='Delete', background_color=(0.70, 0.18, 0.18, 1),
            background_normal='', color=(1, 1, 1, 1),
            size_hint_y=None, height=44,
        )

        def do_edit(*a):
            menu.dismiss()
            def save(name, username):
                contact['name'] = name
                contact['username'] = username
                contact['initials'] = ''.join(p[0].upper() for p in name.split()[:2])
                self._load_contacts()
            AddContactDialog(on_save=save, contact=contact).open()

        def do_delete(*a):
            menu.dismiss()
            CONTACTS.remove(contact)
            self._load_contacts()

        edit_btn.bind(on_press=do_edit)
        del_btn.bind(on_press=do_delete)
        box.add_widget(edit_btn)
        box.add_widget(del_btn)
        menu.add_widget(box)
        menu.open()

    def go_back(self):
        self.manager.current = 'chat_list'