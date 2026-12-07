"""Styled widgets (rules live in layout.kv) and builders that turn model objects into widgets."""
from __future__ import annotations

from kivy.metrics import dp
from kivy.properties import BooleanProperty, ColorProperty, NumericProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import AsyncImage
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.switch import Switch
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex

from ..core import textutil
from . import theme as T


# ── base widgets ──────────────────────────────────────────────────────────
class Surface(BoxLayout):
    bg_color = ColorProperty(T.SURFACE)
    radius = NumericProperty(dp(16))


class TapSurface(ButtonBehavior, Surface):
    pass


class Text(Label):
    muted = BooleanProperty(False)


class OneLine(Label):
    muted = BooleanProperty(False)


class Chip(Label):
    bg_color = ColorProperty(T.ACCENT)


class Avatar(Label):
    bg_color = ColorProperty(T.ACCENT)


class Pill(Button):
    fill = ColorProperty(T.SURFACE_2)


class FilterChip(ToggleButton):
    accent = ColorProperty(T.ACCENT)


class NavButton(ToggleButton):
    pass


class Field(TextInput):
    pass


class Shell(BoxLayout):
    pass


class FeedScreen(Screen):
    pass


class RequestsScreen(Screen):
    pass


class ChatsScreen(Screen):
    pass


class ChatScreen(Screen):
    pass


class ReelsScreen(Screen):
    pass


class AccountsScreen(Screen):
    pass


class ComposeScreen(Screen):
    pass


# ── layout helpers ────────────────────────────────────────────────────────
def _wrap(child, padding=(dp(12), dp(4))) -> BoxLayout:
    box = BoxLayout(size_hint_y=None, padding=padding)
    box.bind(minimum_height=box.setter("height"))
    box.add_widget(child)
    return box


def _auto_height(widget):
    widget.bind(minimum_height=widget.setter("height"))
    return widget


def _spacer() -> Widget:
    return Widget()


def _avatar_column(initial_text: str, color) -> BoxLayout:
    col = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(40))
    col.add_widget(Avatar(text=initial_text, bg_color=color))
    col.add_widget(_spacer())
    return col


def _action(text: str, fill, cb, width=None) -> Pill:
    btn = Pill(text=text, fill=fill, size_hint_y=None, height=dp(36), font_size=dp(13))
    if width:
        btn.size_hint_x, btn.width = None, width
    btn.bind(on_release=lambda *_: cb())
    return btn


def heading(text: str) -> BoxLayout:
    return _wrap(Text(text=text, bold=True, muted=True, font_size=dp(13)), (dp(16), dp(10), dp(16), dp(2)))


def info_text(text: str) -> BoxLayout:
    return _wrap(Text(text=text, muted=True), (dp(16), dp(12)))


def day_separator(label: str) -> BoxLayout:
    row = BoxLayout(size_hint_y=None, height=dp(30))
    row.add_widget(_spacer())
    row.add_widget(Chip(text=label, bg_color=T.SURFACE_2, pos_hint={"center_y": 0.5}))
    row.add_widget(_spacer())
    return row


# ── feed ──────────────────────────────────────────────────────────────────
def post_bubble(post, accent_hex: str, label: str, on_open) -> BoxLayout:
    accent = get_color_from_hex(accent_hex)
    row = _auto_height(BoxLayout(size_hint_y=None, padding=(dp(10), dp(4)), spacing=dp(8)))
    bubble = _auto_height(Surface(orientation="vertical", size_hint_y=None, padding=dp(12), spacing=dp(6)))

    head = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(8))
    head.add_widget(OneLine(text=post.author_name, bold=True))
    head.add_widget(Chip(text=label, bg_color=accent, pos_hint={"center_y": 0.5}))
    head.add_widget(OneLine(text=textutil.relative_time(post.created_at), muted=True, halign="right",
                            size_hint_x=None, width=dp(46), font_size=dp(12)))
    bubble.add_widget(head)
    bubble.add_widget(OneLine(text=post.author_handle, muted=True, size_hint_y=None, height=dp(16),
                              font_size=dp(12)))
    if post.note:
        bubble.add_widget(Text(text=post.note, muted=True, font_size=dp(12)))
    if post.text:
        bubble.add_widget(Text(text=post.text))
    shot = next((m for m in post.media if m.preview_url or m.kind == "image"), None)
    if shot:
        bubble.add_widget(AsyncImage(source=shot.preview_url or shot.url, size_hint_y=None, height=dp(190),
                                     fit_mode="contain"))
    elif post.is_reel:
        bubble.add_widget(Text(text="Video", muted=True, font_size=dp(12)))
    if post.url:
        bubble.add_widget(_action("Open original", T.SURFACE_2, lambda: on_open(post.url)))
    row.add_widget(_avatar_column(textutil.initial(post.author_name), accent))
    row.add_widget(bubble)
    return row


# ── requests ──────────────────────────────────────────────────────────────
def request_card(req, accent_hex, label, on_accept, on_decline, on_open) -> BoxLayout:
    accent = get_color_from_hex(accent_hex)
    card = _auto_height(Surface(orientation="vertical", size_hint_y=None, padding=dp(12), spacing=dp(8)))
    top = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(10))
    top.add_widget(Avatar(text=textutil.initial(req.name), bg_color=accent))
    names = BoxLayout(orientation="vertical")
    names.add_widget(OneLine(text=req.name, bold=True))
    names.add_widget(OneLine(text=req.handle, muted=True, font_size=dp(12)))
    top.add_widget(names)
    top.add_widget(Chip(text=label, bg_color=accent, pos_hint={"center_y": 0.5}))
    card.add_widget(top)
    kind = "wants to follow you" if req.kind == "follow_request" else "started following you"
    card.add_widget(Text(text=f"{req.name} {kind} - {textutil.relative_time(req.created_at)}", muted=True,
                         font_size=dp(13)))
    buttons = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(8))
    if req.actionable:
        buttons.add_widget(_action("Accept", T.OK, on_accept))
        buttons.add_widget(_action("Decline", T.DANGER, on_decline))
    elif req.url:
        buttons.add_widget(_action("View profile", T.SURFACE_2, lambda: on_open(req.url)))
    if buttons.children:
        card.add_widget(buttons)
    return _wrap(card)


# ── chats ─────────────────────────────────────────────────────────────────
def conversation_row(conv, accent_hex, label, on_open) -> BoxLayout:
    accent = get_color_from_hex(accent_hex)
    row = TapSurface(size_hint_y=None, height=dp(72), padding=dp(12), spacing=dp(10))
    row.add_widget(Avatar(text=textutil.initial(conv.title), bg_color=accent))
    mid = BoxLayout(orientation="vertical")
    top = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(6))
    top.add_widget(OneLine(text=conv.title, bold=True))
    top.add_widget(Chip(text=label, bg_color=accent, pos_hint={"center_y": 0.5}))
    mid.add_widget(top)
    mid.add_widget(OneLine(text=textutil.clip(conv.last_text, 80), muted=True, font_size=dp(13)))
    row.add_widget(mid)
    side = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(46))
    side.add_widget(OneLine(text=textutil.relative_time(conv.last_at), muted=True, font_size=dp(12),
                            halign="right"))
    if conv.unread:
        side.add_widget(Chip(text=str(conv.unread), bg_color=T.ACCENT, pos_hint={"right": 1}))
    else:
        side.add_widget(_spacer())
    row.add_widget(side)
    row.bind(on_release=lambda *_: on_open())
    return _wrap(row)


def message_bubble(msg) -> BoxLayout:
    row = _auto_height(BoxLayout(size_hint_y=None, padding=(dp(10), dp(3))))
    bubble = _auto_height(Surface(orientation="vertical", size_hint=(0.82, None), padding=dp(10), spacing=dp(2),
                                  bg_color=T.MINE if msg.mine else T.SURFACE, radius=dp(14)))
    bubble.add_widget(Text(text=msg.text))
    bubble.add_widget(OneLine(text=textutil.relative_time(msg.created_at), muted=True, size_hint_y=None,
                              height=dp(14), font_size=dp(11), halign="right"))
    gap = Widget(size_hint_x=0.18)
    if msg.mine:
        row.add_widget(gap)
        row.add_widget(bubble)
    else:
        row.add_widget(bubble)
        row.add_widget(gap)
    return row


# ── reels ─────────────────────────────────────────────────────────────────
def reel_card(post, accent_hex, label, on_play) -> BoxLayout:
    accent = get_color_from_hex(accent_hex)
    card = _auto_height(TapSurface(orientation="vertical", size_hint_y=None, padding=dp(12), spacing=dp(8)))
    if post.media and (post.media[0].preview_url):
        card.add_widget(AsyncImage(source=post.media[0].preview_url, size_hint_y=None, height=dp(220),
                                   fit_mode="contain"))
    top = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(8))
    top.add_widget(OneLine(text=post.author_name, bold=True))
    top.add_widget(Chip(text=label, bg_color=accent, pos_hint={"center_y": 0.5}))
    card.add_widget(top)
    if post.text:
        card.add_widget(Text(text=textutil.clip(post.text, 160), muted=True, font_size=dp(13)))
    card.add_widget(_action("Play", accent, lambda: on_play(post.url)))
    card.bind(on_release=lambda *_: on_play(post.url))
    return _wrap(card)


# ── accounts ──────────────────────────────────────────────────────────────
def account_row(account, accent_hex, label, on_toggle, on_remove) -> BoxLayout:
    accent = get_color_from_hex(accent_hex)
    row = Surface(size_hint_y=None, height=dp(72), padding=dp(12), spacing=dp(8))
    row.add_widget(Avatar(text=textutil.initial(account.display_name), bg_color=accent))
    mid = BoxLayout(orientation="vertical")
    mid.add_widget(OneLine(text=account.display_name, bold=True))
    mid.add_widget(OneLine(text=f"{label}  {account.handle}", muted=True, font_size=dp(12)))
    row.add_widget(mid)
    sw = Switch(active=account.enabled, size_hint_x=None, width=dp(96))
    sw.bind(active=lambda _w, v: on_toggle(v))
    row.add_widget(sw)
    row.add_widget(_action("Remove", T.DANGER, on_remove, width=dp(78)))
    return _wrap(row)


def provider_button(text, accent_hex, cb) -> BoxLayout:
    accent = get_color_from_hex(accent_hex)
    row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(10), padding=(dp(12), dp(4)))
    row.add_widget(Avatar(text=textutil.initial(text), bg_color=accent))
    btn = _action(text, accent, cb)
    btn.size_hint_x = 1
    row.add_widget(btn)
    return _wrap(row, (0, 0))


def planned_row(label, note) -> BoxLayout:
    card = _auto_height(Surface(orientation="vertical", size_hint_y=None, padding=dp(12), spacing=dp(2),
                                bg_color=T.SURFACE))
    card.add_widget(Text(text=label, bold=True))
    card.add_widget(Text(text=note, muted=True, font_size=dp(12)))
    return _wrap(card)
