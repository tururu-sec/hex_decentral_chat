#!/usr/bin/env python3
"""
Hex.Team – пример Kivy-приложения для P2P-чата.

Использует chat_backend: P2P-логика работает в фоновом потоке,
события (приглашения, сообщения) приходят в event_queue и обрабатываются
по таймеру Clock для обновления UI в главном потоке.

Запуск (нужен kivy):
  pip install kivy
  python hex_kivy_app.py
"""

from __future__ import annotations

import time
from typing import Any, List

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import ListProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.recycleview import RecycleView
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from chat_backend import EVENT_INVITE, EVENT_MESSAGE, HexChatBackend

KV = """
BoxLayout:
    orientation: "vertical"
    padding: 10
    spacing: 5

    Label:
        id: peer_id_label
        size_hint_y: None
        height: 30
        text: "Peer ID: ..."
        halign: "left"
        valign: "middle"

    ScrollView:
        id: peers_scroll
        size_hint_y: None
        height: 120
        do_scroll_x: False
        BoxLayout:
            id: peers_box
            orientation: "vertical"
            size_hint_y: None
            height: self.minimum_height
            padding: 5

    BoxLayout:
        size_hint_y: None
        height: 40
        spacing: 5
        Button:
            text: "Обновить пиры"
            on_press: app.refresh_peers()
        Button:
            text: "Новый чат"
            on_press: app.open_create_chat()
        Button:
            text: "Чаты"
            on_press: app.open_chats_list()

    Label:
        size_hint_y: None
        height: 24
        text: "Уведомления"
    ScrollView:
        size_hint_y: 1
        do_scroll_x: False
        Label:
            id: log_label
            size_hint_y: None
            height: self.texture_size[1]
            text_size: self.width, None
            padding: 5, 5
            text: "Ожидание событий..."
"""


class HexKivyApp(App):
    backend: HexChatBackend = ObjectProperty(None, allownone=True)
    _clock_events: List[Any] = []
    _open_chat_id: str | None = None
    _chat_hist_label: Label | None = None

    def build(self):
        self.backend = HexChatBackend()
        try:
            peer_id = self.backend.start(port=0)
            self._log(f"Запущен. Peer ID: {peer_id[:16]}...")
        except Exception as e:
            self._log(f"Ошибка запуска: {e}")
            return Label(text=f"Ошибка: {e}")
        root = Builder.load_string(KV)
        root.ids.peer_id_label.text = f"Peer ID: {self.backend.get_peer_id()[:24]}..."
        self._schedule_poll()
        return root

    def _schedule_poll(self):
        """Опрос событий backend раз в 0.5 сек (в главном потоке Kivy)."""
        ev = Clock.schedule_interval(self._poll_events, 0.5)
        self._clock_events.append(ev)
        ev_refresh = Clock.schedule_interval(self._refresh_open_chat, 2.0)
        self._clock_events.append(ev_refresh)

    def _poll_events(self, dt):
        if not self.backend or not self.root:
            return
        for ev, data in self.backend.poll_events():
            if ev == EVENT_INVITE:
                self._on_invite(data)
            elif ev == EVENT_MESSAGE:
                self._on_message(data)

    def _on_invite(self, data: dict):
        chat_id = data.get("chat_id", "")
        from_peer = data.get("from_peer", "")
        chat_name = data.get("chat_name", "")
        content = BoxLayout(orientation="vertical", padding=10, spacing=10)
        content.add_widget(Label(text=f"Пир {from_peer[:16]}... приглашает в чат:\n{chat_name}"))
        result = {"accepted": None}

        def accept(_):
            result["accepted"] = True
            popup.dismiss()
            try:
                self.backend.accept_invite(chat_id, from_peer, chat_name)
                self._log("Приглашение принято.")
            except Exception as e:
                self._log(f"Ошибка: {e}")

        def reject(_):
            result["accepted"] = False
            popup.dismiss()

        btn_box = BoxLayout(size_hint_y=None, height=40, spacing=5)
        btn_box.add_widget(Button(text="Принять", on_press=accept))
        btn_box.add_widget(Button(text="Отклонить", on_press=reject))
        content.add_widget(btn_box)
        popup = Popup(title="Приглашение в чат", content=content, size_hint=(0.8, 0.4))
        popup.open()

    def _on_message(self, data: dict):
        ts = time.strftime("%H:%M", time.localtime(data.get("ts", time.time())))
        self._log(f"[{ts}] {data.get('from_peer', '')[:8]}...: {data.get('content', '')[:50]}")
        if getattr(self, "_open_chat_id", None) == data.get("chat_id"):
            self._refresh_open_chat()

    def _refresh_open_chat(self) -> None:
        """Обновить текст истории в открытом окне чата."""
        if not self.backend or not self._open_chat_id or not self._chat_hist_label:
            return
        try:
            msgs = self.backend.list_messages(self._open_chat_id, limit=15)
            hist = "\n".join(
                f"[{time.strftime('%H:%M', time.localtime(r['ts']))}] {r['sender_id'][:8]}: {r['content'][:40]}"
                for r in msgs
            ) or "Нет сообщений"
            self._chat_hist_label.text = hist
            self._chat_hist_label.height = min(200, len(msgs) * 22)
        except Exception:
            pass

    def _clear_open_chat(self) -> None:
        self._open_chat_id = None
        self._chat_hist_label = None

    def _log(self, msg: str):
        if self.root and hasattr(self.root, "ids") and "log_label" in self.root.ids:
            lbl = self.root.ids.log_label
            lbl.text = (lbl.text or "") + msg + "\n"

    def refresh_peers(self):
        if not self.backend or not self.root:
            return
        peers = self.backend.list_peers()
        box = self.root.ids.peers_box
        box.clear_widgets()
        for p in peers:
            pid = p.get("peer_id", "")[:20]
            box.add_widget(Label(text=f"{pid}... @ {p.get('addr_str', '')}", size_hint_y=None, height=24))

    def open_create_chat(self):
        if not self.backend:
            return
        peers = self.backend.list_peers()
        if not peers:
            self._log("Нет пиров. Подождите обнаружения.")
            return
        content = BoxLayout(orientation="vertical", padding=10, spacing=5)
        content.add_widget(Label(text="Выберите пиров (номера через запятую):", size_hint_y=None, height=30))
        for i, p in enumerate(peers, 1):
            content.add_widget(Label(text=f"  {i}) {p['peer_id'][:16]}...", size_hint_y=None, height=22))
        name_input = TextInput(hint_text="Название чата", size_hint_y=None, height=36, multiline=False)
        content.add_widget(name_input)
        idx_input = TextInput(hint_text="1,2", size_hint_y=None, height=36, multiline=False)
        content.add_widget(idx_input)

        def create(_):
            try:
                indices = [int(x.strip()) for x in idx_input.text.split(",") if x.strip()]
                selected = [peers[i - 1]["peer_id"] for i in indices if 1 <= i <= len(peers)]
                if not selected:
                    self._log("Никого не выбрано.")
                    popup.dismiss()
                    return
                name = name_input.text.strip() or "HexChat"
                cid, n = self.backend.create_chat(name, selected)
                self._log(f"Чат '{n}' создан (id={cid[:8]}).")
            except Exception as e:
                self._log(f"Ошибка: {e}")
            popup.dismiss()

        content.add_widget(Button(text="Создать чат", size_hint_y=None, height=40, on_press=create))
        popup = Popup(title="Новый чат", content=content, size_hint=(0.9, 0.7))
        popup.open()

    def open_chats_list(self):
        if not self.backend:
            return
        chats = self.backend.list_chats()
        content = ScrollView()
        box = BoxLayout(orientation="vertical", size_hint_y=None, padding=10, spacing=5)
        box.bind(minimum_height=box.setter("height"))
        for row in chats:
            name = row.get("name", "")
            cid = row.get("chat_id", "")[:8]
            btn = Button(
                text=f"{name} (id={cid})",
                size_hint_y=None,
                height=40,
                on_press=lambda b, r=row: self._open_chat_send(r),
            )
            box.add_widget(btn)
        content.add_widget(box)
        popup = Popup(title="Чаты", content=content, size_hint=(0.85, 0.6))
        popup.open()

    def _open_chat_send(self, chat_row: dict):
        chat_id = chat_row.get("chat_id", "")
        name = chat_row.get("name", "")
        content = BoxLayout(orientation="vertical", padding=10, spacing=5)
        content.add_widget(Label(text=f"Чат: {name}", size_hint_y=None, height=28))
        msgs = self.backend.list_messages(chat_id, limit=15)
        hist = "\n".join(
            f"[{time.strftime('%H:%M', time.localtime(r['ts']))}] {r['sender_id'][:8]}: {r['content'][:40]}"
            for r in msgs
        ) or "Нет сообщений"
        hist_label = Label(text=hist, size_hint_y=None, height=min(200, len(msgs) * 22))
        content.add_widget(hist_label)
        self._open_chat_id = chat_id
        self._chat_hist_label = hist_label
        text_input = TextInput(hint_text="Сообщение", size_hint_y=None, height=40, multiline=False)

        def send(_):
            t = text_input.text.strip()
            if not t:
                return
            try:
                self.backend.send_message(chat_id, t)
                self._log("Сообщение отправлено.")
            except Exception as e:
                self._log(f"Ошибка: {e}")
            popup.dismiss()

        content.add_widget(text_input)
        content.add_widget(Button(text="Отправить", size_hint_y=None, height=40, on_press=send))
        popup = Popup(title=name, content=content, size_hint=(0.9, 0.5))
        popup.bind(on_dismiss=lambda *a: self._clear_open_chat())
        popup.open()

    def on_stop(self):
        for ev in self._clock_events:
            ev.cancel()
        self._clock_events.clear()


if __name__ == "__main__":
    HexKivyApp().run()
