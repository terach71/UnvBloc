"""UnvBloc app controller: wires the UI to the Service. Network work runs off the UI thread."""
from __future__ import annotations

import logging
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.utils import get_color_from_hex, platform

from .. import APP_NAME
from ..core import textutil
from ..core.providers import PLANNED
from ..core.providers.base import LoginStep
from ..core.service import Service, describe_error
from . import theme as T
from . import widgets as W

log = logging.getLogger("unvbloc")
AUTO_REFRESH_SECONDS = 120


def open_url(url: str) -> None:
    """Open http(s) links only, in the system browser."""
    if not url or not url.lower().startswith(("https://", "http://")):
        return
    if platform == "android":
        from jnius import autoclass  # type: ignore
        Intent, Uri = autoclass("android.content.Intent"), autoclass("android.net.Uri")
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    else:
        webbrowser.open(url)


class UnvBlocApp(App):
    # ══ lifecycle ═════════════════════════════════════════════════════════
    def build(self):
        self.title = APP_NAME
        Window.clearcolor = T.BG
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._on_key)
        # NOTE: the file is deliberately NOT named unvbloc.kv: Kivy auto-loads that name for UnvBlocApp,
        # and loading it twice duplicates every widget.
        Builder.load_file(str(Path(__file__).with_name("layout.kv")))
        self.service = Service(self.user_data_dir)
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.feed, self.requests, self.convs = [], [], []
        self.feed_filter = None
        self.current_conv = None
        self._loaded = {"feed": False, "requests": False, "chats": False}
        self._targets: dict = {}
        self.shell = W.Shell()
        Clock.schedule_once(lambda _dt: self.startup(), 0.2)
        Clock.schedule_interval(lambda _dt: self.auto_refresh(), AUTO_REFRESH_SECONDS)
        return self.shell

    def on_pause(self):
        return True            # keep the app alive when the user switches away (Android)

    def _on_key(self, _win, key, *_args):
        if key == 27:          # Android back button / Esc
            current = self.shell.ids.sm.current
            if current == "chat":
                self.go("chats")
            elif current != "feed":
                self.go("feed")
            else:
                return False   # let the OS close the app
            return True
        return False

    def startup(self):
        self.render_feed_chips()
        self.render_feed()
        if self.service.accounts():
            self.refresh_all()

    def auto_refresh(self):
        if self.service.accounts(only_enabled=True):
            self.refresh_all(quiet=True)

    def refresh_all(self, quiet=False):
        self.refresh_feed()
        self.refresh_requests()
        self.refresh_chats()

    # ══ helpers ═══════════════════════════════════════════════════════════
    def bg(self, fn, done, *args):
        fut = self.pool.submit(fn, *args)

        def finished(f):
            try:
                result, exc = f.result(), None
            except Exception as e:  # noqa: BLE001 - reported to the UI
                result, exc = None, e
            Clock.schedule_once(lambda _dt: done(result, exc))

        fut.add_done_callback(finished)

    def screen(self, name):
        return self.shell.ids.sm.get_screen(name)

    def provider(self, key):
        return self.service.providers[key]

    def go(self, name):
        self.shell.ids.sm.current = name
        tab = {"chat": "chats", "compose": "feed"}.get(name, name)
        nav = self.shell.ids.get("nav_" + tab)
        if nav is not None:
            nav.state = "down"
        if name == "requests" and not self._loaded["requests"]:
            self.refresh_requests()
        elif name == "chats" and not self._loaded["chats"]:
            self.refresh_chats()
        elif name == "accounts":
            self.render_accounts()
        elif name == "reels":
            self.render_reels_controls()
            self.render_reels()
        elif name == "compose":
            self.setup_compose()

    def _status(self, screen_name, text):
        self.screen(screen_name).ids.status.text = text

    def _done_text(self, res) -> str:
        text = "Updated " + datetime.now().strftime("%H:%M")
        if res.errors:
            first_label, first_msg = next(iter(res.errors.items()))
            more = f" (+{len(res.errors) - 1} more)" if len(res.errors) > 1 else ""
            text += f"  |  Problem: {first_label}: {first_msg}{more}"
        return text

    @staticmethod
    def _empty(box, text):
        box.add_widget(W.info_text(text))

    def _no_accounts_hint(self):
        return "No accounts yet. Open the Accounts tab and add one (try the Demo account to explore)."

    # ══ feed (chat-group style) ═══════════════════════════════════════════
    def refresh_feed(self):
        self._status("feed", "Refreshing...")
        self.bg(self.service.refresh_feed, self._feed_done)

    def _feed_done(self, res, exc):
        if exc:
            self._status("feed", describe_error(exc))
            return
        self.feed, self._loaded["feed"] = res.items, True
        self._status("feed", self._done_text(res))
        self.render_feed_chips()
        self.render_feed()
        if self.shell.ids.sm.current == "reels":
            self.render_reels()

    def render_feed_chips(self):
        box = self.screen("feed").ids.chips
        box.clear_widgets()
        keys = []
        for a in self.service.accounts():
            if a.provider not in keys:
                keys.append(a.provider)
        if not keys:
            return
        entries = [(None, "All", T.ACCENT)] + [(k, self.provider(k).label, get_color_from_hex(self.provider(k).color))
                                               for k in keys]
        if self.feed_filter not in keys:
            self.feed_filter = None
        for key, label, color in entries:
            chip = W.FilterChip(text=label, group="feedfilter", allow_no_selection=False, accent=color,
                                state="down" if key == self.feed_filter else "normal")
            chip.bind(on_release=lambda _w, k=key: self.set_feed_filter(k))
            box.add_widget(chip)

    def set_feed_filter(self, key):
        self.feed_filter = key
        self.render_feed()

    def render_feed(self):
        scr = self.screen("feed")
        box = scr.ids.list
        box.clear_widgets()
        if not self.service.accounts():
            self._empty(box, self._no_accounts_hint())
            return
        posts = [p for p in reversed(self.feed) if self.feed_filter in (None, p.provider)][-120:]  # oldest -> newest
        if not posts:
            self._empty(box, "Nothing here yet. Pull Refresh, or check the Accounts tab.")
            return
        last_day = None
        for p in posts:
            day = textutil.day_label(p.created_at)
            if day != last_day:
                box.add_widget(W.day_separator(day))
                last_day = day
            prov = self.provider(p.provider)
            box.add_widget(W.post_bubble(p, prov.color, prov.label, open_url))
        for delay in (0.15, 0.5):
            Clock.schedule_once(lambda _dt: setattr(scr.ids.scroll, "scroll_y", 0), delay)   # jump to newest

    # ══ requests ══════════════════════════════════════════════════════════
    def refresh_requests(self):
        self._status("requests", "Refreshing...")
        self.bg(self.service.refresh_requests, self._requests_done)

    def _requests_done(self, res, exc):
        if exc:
            self._status("requests", describe_error(exc))
            return
        self.requests, self._loaded["requests"] = res.items, True
        self._status("requests", self._done_text(res))
        self.render_requests()

    def render_requests(self):
        box = self.screen("requests").ids.list
        box.clear_widgets()
        pending = sum(1 for r in self.requests if r.actionable)
        self.shell.ids.nav_requests.text = f"Requests ({pending})" if pending else "Requests"
        if not self.requests:
            self._empty(box, self._no_accounts_hint() if not self.service.accounts() else "No requests right now.")
            return
        for section, kind in (("Waiting for your answer", True), ("New followers", False)):
            items = [r for r in self.requests if r.actionable == kind]
            if not items:
                continue
            box.add_widget(W.heading(section))
            for r in items:
                prov = self.provider(r.provider)
                box.add_widget(W.request_card(
                    r, prov.color, prov.label,
                    on_accept=lambda r=r: self.respond(r, True), on_decline=lambda r=r: self.respond(r, False),
                    on_open=open_url))

    def respond(self, req, accept):
        def done(_res, exc):
            if exc:
                self._status("requests", describe_error(exc))
                return
            self.requests = [r for r in self.requests if r.id != req.id]
            self._status("requests", "Accepted." if accept else "Declined.")
            self.render_requests()
        self.bg(self.service.respond, done, req, accept)

    # ══ chats ═════════════════════════════════════════════════════════════
    def refresh_chats(self):
        self._status("chats", "Refreshing...")
        self.bg(self.service.refresh_conversations, self._chats_done)

    def _chats_done(self, res, exc):
        if exc:
            self._status("chats", describe_error(exc))
            return
        self.convs, self._loaded["chats"] = res.items, True
        self._status("chats", self._done_text(res))
        self.render_chats()

    def render_chats(self):
        box = self.screen("chats").ids.list
        box.clear_widgets()
        unread = sum(c.unread for c in self.convs)
        self.shell.ids.nav_chats.text = f"Chats ({unread})" if unread else "Chats"
        if not self.convs:
            self._empty(box, self._no_accounts_hint() if not self.service.accounts() else "No conversations yet.")
            return
        for c in self.convs:
            prov = self.provider(c.provider)
            box.add_widget(W.conversation_row(c, prov.color, prov.label, lambda c=c: self.open_chat(c)))

    def open_chat(self, conv):
        self.current_conv = conv
        scr = self.screen("chat")
        scr.ids.title.text = conv.title
        scr.ids.list.clear_widgets()
        self.go("chat")

        def done(msgs, exc):
            scr.ids.list.clear_widgets()
            if exc:
                self._empty(scr.ids.list, describe_error(exc))
                return
            conv.unread = 0
            self.render_chats()
            for m in msgs:
                scr.ids.list.add_widget(W.message_bubble(m))
            if not msgs:
                self._empty(scr.ids.list, "No messages yet.")
            for delay in (0.15, 0.5):
                Clock.schedule_once(lambda _dt: setattr(scr.ids.scroll, "scroll_y", 0), delay)
        self.bg(self.service.messages, done, conv)

    def send_message(self, text):
        text = (text or "").strip()
        if not text or self.current_conv is None:
            return
        scr = self.screen("chat")

        def done(msg, exc):
            if exc:
                scr.ids.list.add_widget(W.info_text("Not sent: " + describe_error(exc)))
                return
            scr.ids.input.text = ""
            scr.ids.list.add_widget(W.message_bubble(msg))
            Clock.schedule_once(lambda _dt: setattr(scr.ids.scroll, "scroll_y", 0), 0.15)
        self.bg(self.service.send_message, done, self.current_conv, text)

    # ══ reels ═════════════════════════════════════════════════════════════
    def render_reels_controls(self):
        ids = self.screen("reels").ids
        ids.master.active = self.service.reels_enabled()
        ids.platforms.clear_widgets()
        keys = []
        for a in self.service.accounts():
            if a.provider not in keys:
                keys.append(a.provider)
        for k in keys:
            prov = self.provider(k)
            chip = W.FilterChip(text=prov.label, accent=get_color_from_hex(prov.color),
                                state="down" if self.service.reel_platform_enabled(k) else "normal")
            chip.bind(on_release=lambda w, k=k: self.set_reel_platform(k, w.state == "down"))
            ids.platforms.add_widget(chip)

    def set_reels_master(self, active):
        if active != self.service.reels_enabled():
            self.service.set_reels_enabled(active)
            self.render_reels()

    def set_reel_platform(self, key, enabled):
        self.service.set_reel_platform_enabled(key, enabled)
        self.render_reels()

    def render_reels(self):
        box = self.screen("reels").ids.list
        box.clear_widgets()
        if not self.service.reels_enabled():
            self._empty(box, "Reels are switched off. Turn the switch on to see video posts from all platforms.")
            return
        reels = self.service.reels()
        if not reels:
            self._empty(box, "No video posts in your feeds right now. Tap the platform chips to include or "
                             "exclude platforms.")
            return
        for p in reels:
            prov = self.provider(p.provider)
            box.add_widget(W.reel_card(p, prov.color, prov.label, open_url))

    # ══ accounts ══════════════════════════════════════════════════════════
    def render_accounts(self):
        box = self.screen("accounts").ids.list
        box.clear_widgets()
        accounts = self.service.accounts()
        box.add_widget(W.heading("CONNECTED"))
        if not accounts:
            box.add_widget(W.info_text("Nothing connected yet."))
        for a in accounts:
            prov = self.provider(a.provider)
            box.add_widget(W.account_row(a, prov.color, prov.label,
                                         on_toggle=lambda v, a=a: self.toggle_account(a, v),
                                         on_remove=lambda a=a: self.remove_account(a)))
        box.add_widget(W.heading("ADD AN ACCOUNT"))
        for key, prov in self.service.providers.items():
            box.add_widget(W.provider_button(prov.label, prov.color, lambda k=key: self.begin_login(k)))
        box.add_widget(W.heading("NOT AVAILABLE YET"))
        for p in PLANNED:
            box.add_widget(W.planned_row(p.label, p.note))
        box.add_widget(W.info_text(f"Secrets are kept in: {self.service.secrets.backend}."))

    def toggle_account(self, account, enabled):
        self.service.set_enabled(account.id, enabled)
        self.refresh_all()

    def remove_account(self, account):
        self.service.remove_account(account.id)
        self.feed = [p for p in self.feed if p.account_id != account.id]
        self.requests = [r for r in self.requests if r.account_id != account.id]
        self.convs = [c for c in self.convs if c.account_id != account.id]
        self.render_accounts()
        self.render_feed_chips()
        self.render_feed()
        self.render_requests()
        self.render_chats()

    # ── login dialog (works for every provider: it just renders LoginStep) ──
    def begin_login(self, provider_key):
        try:
            self.show_login(provider_key, self.service.login_start(provider_key))
        except Exception as exc:  # noqa: BLE001
            self._status("feed", describe_error(exc))

    def show_login(self, provider_key, step: LoginStep):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        content.add_widget(W.Text(text=step.message, muted=True, font_size=dp(13)))
        inputs = {}
        for f in step.fields:
            content.add_widget(W.OneLine(text=f.label, muted=True, size_hint_y=None, height=dp(18), font_size=dp(12)))
            ti = W.Field(text=f.default, hint_text=f.hint, password=f.secret, multiline=False,
                         size_hint_y=None, height=dp(44))
            inputs[f.key] = ti
            content.add_widget(ti)
        error = W.Text(text="", font_size=dp(13))
        error.color = T.DANGER
        content.add_widget(error)
        buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        popup = Popup(title=step.title, content=content, size_hint=(0.94, None), height=dp(300 + 70 * len(step.fields)),
                      auto_dismiss=False, background="", background_color=T.SURFACE, title_color=T.TEXT,
                      separator_color=T.ACCENT)

        cancel = W.Pill(text="Cancel")
        cancel.bind(on_release=lambda *_: popup.dismiss())
        buttons.add_widget(cancel)
        if step.open_url:
            browse = W.Pill(text="Open page")
            browse.bind(on_release=lambda *_: open_url(step.open_url))
            buttons.add_widget(browse)
        go_btn = W.Pill(text="Next" if step.fields else "Add", fill=T.ACCENT)
        buttons.add_widget(go_btn)
        content.add_widget(buttons)

        def submit(*_):
            values = {k: w.text for k, w in inputs.items()}
            go_btn.disabled, error.text = True, "Working..."

            def done(result, exc):
                go_btn.disabled = False
                if exc:
                    error.text = describe_error(exc)
                    return
                popup.dismiss()
                if isinstance(result, LoginStep):
                    self.show_login(provider_key, result)
                else:
                    self.render_accounts()
                    self.render_feed_chips()
                    self.refresh_all()
            self.bg(self.service.login_next, done, provider_key, step, values)

        go_btn.bind(on_release=submit)
        popup.open()

    # ══ compose (post to any / all) ═══════════════════════════════════════
    def setup_compose(self):
        ids = self.screen("compose").ids
        ids.targets.clear_widgets()
        self._targets = {}
        accounts = self.service.accounts(only_enabled=True)
        for a in accounts:
            prov = self.provider(a.provider)
            if not prov.supports("post"):
                continue
            chip = W.FilterChip(text=f"{prov.label} {a.handle}", state="down",
                                accent=get_color_from_hex(prov.color))
            chip.bind(on_release=lambda *_: self.on_compose_text(ids.text.text))
            self._targets[a.id] = chip
            ids.targets.add_widget(chip)
        ids.results.text = "" if accounts else self._no_accounts_hint()
        self.on_compose_text(ids.text.text)

    def selected_targets(self):
        return [aid for aid, chip in self._targets.items() if chip.state == "down"]

    def on_compose_text(self, text):
        ids = self.screen("compose").ids
        limit = self.service.char_limit(self.selected_targets())
        ids.counter.text = f"{len(text)}/{limit}" if limit else f"{len(text)}"
        ids.counter.color = T.DANGER if limit and len(text) > limit else T.MUTED

    def submit_post(self, text):
        ids = self.screen("compose").ids
        targets = self.selected_targets()
        if not text.strip():
            ids.results.text = "Write something first."
            return
        if not targets:
            ids.results.text = "Pick at least one account to post to."
            return
        ids.results.text = "Posting..."

        def done(results, exc):
            if exc:
                ids.results.text = describe_error(exc)
                return
            lines = []
            for r in results:
                acc = self.service.account(r.account_id)
                name = self.service.label(acc) if acc else r.account_id
                lines.append(f"{'Posted' if r.ok else 'FAILED'}: {name}" + ("" if r.ok else f" - {r.detail}"))
            ids.results.text = "\n".join(lines)
            if all(r.ok for r in results):
                ids.text.text = ""
                self.refresh_feed()
        self.bg(self.service.publish, done, text, targets)
