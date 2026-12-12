"""Composition root + application controller (wires layers together)."""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
from pathlib import Path
from tkinter import filedialog, messagebox

from . import APP_NAME, __version__
from .domain.errors import NotifierError, StateError
from .domain.models import AppState, Item
from .i18n import Translator
from .infrastructure import diagnostics, ollama_installer
from .infrastructure.state_repository import StateRepository
from .services.demo_service import export_demo_compose
from .services.events import Event, EventKind
from .services.runner import MonitorRunner
from .ui import tk_safety
from .ui.components import run_async
from .ui.item_wizard import open_item_wizard
from .ui.main_window import MainWindow
from .ui.panels import describe_error
from .ui.setup_wizard import open_setup_wizard


class AppController:
    def __init__(self, repo: StateRepository | None = None) -> None:
        self.repo = repo or StateRepository()
        self._events: queue.Queue[Event] = queue.Queue()
        self.ops: dict[str, dict] = {}            # live operations (progress) keyed "item:job"
        self.activity_log: list[tuple[str, str, str]] = []
        self.checking = False                      # model preflight in progress
        self.banner = ""                           # last blocking error shown on Home
        try:
            self.state = self.repo.load()
            self._load_error: str | None = None
        except StateError as exc:
            self.state, self._load_error = AppState(), str(exc)
        if not self.repo.path.exists():                       # first run: follow the system language
            import locale
            lang = (locale.getlocale()[0] or os.environ.get("LANG", "")).lower()
            self.state.settings.language = "pt" if lang.startswith("pt") else "en"
        self.tr = Translator(self.state.settings.language)
        self.runner = MonitorRunner(self.state, self._events.put)
        self.window: MainWindow | None = None

    # ---- lifecycle -----------------------------------------------------------
    def _start_local_ollama(self) -> None:
        """After a reboot nothing serves the Ollama we installed: start it quietly in the background."""
        url = self.state.settings.ollama_url

        def work() -> None:
            try:
                if ollama_installer.is_local(url) and ollama_installer.find_binary():
                    ollama_installer.ensure_running(url)
            except (NotifierError, OSError):
                pass      # the model check before each job reports the problem to the user

        threading.Thread(target=work, daemon=True).start()

    def run(self) -> None:
        self._start_local_ollama()
        self.window = MainWindow(self)
        tk_safety.install(self.window)
        self.window.report_callback_exception = sys.excepthook
        if self._load_error:
            messagebox.showerror(self.tr.t("msg.title_error"),
                                 self.tr.t("msg.state_error", error=self._load_error))
        s = self.state.settings
        if not (s.bot_token and s.validated_model):          # first run: guide the user
            self.window.after(400, self.open_setup)
        self.window.mainloop()

    def quit(self) -> None:
        self.runner.stop()
        self.save()
        if self.window:
            self.window.destroy()

    def save(self) -> None:
        try:
            self.repo.save(self.state)
        except StateError as exc:
            messagebox.showerror(self.tr.t("msg.title_error"), self.tr.t("msg.state_error", error=exc))

    # ---- guided flows ------------------------------------------------------------
    def open_setup(self, start: int = 0) -> None:
        open_setup_wizard(self.window, self.tr, self.state.settings, self._setup_done,
                          self._language_from_setup, start)

    def _language_from_setup(self, code: str) -> None:
        """Language is the first wizard step: switch, redraw, and reopen the wizard on the next step."""
        self.tr.set_language(code)
        self.state.settings.language = code
        self.save()
        self.window._build()
        self.window.after(150, lambda: self.open_setup(start=1))

    def _setup_done(self) -> None:
        self.save()
        self.window._settings_built = False
        for w in self.window.pages["settings"].winfo_children():
            w.destroy()
        self.window.refresh()
        self.window.show("items")
        if not self.state.items:
            self.window.after(250, self.new_item)

    def new_item(self) -> None:
        open_item_wizard(self.window, self.tr, self.state.settings, None, self.save_item)

    def edit_item(self, item: Item) -> None:
        open_item_wizard(self.window, self.tr, self.state.settings, item, self.save_item)

    # ---- commands invoked by the UI ------------------------------------------------
    def save_item(self, item: Item) -> None:
        for i, existing in enumerate(self.state.items):
            if existing.id == item.id:
                self.state.items[i] = item
                break
        else:
            self.state.items.append(item)
        self.save()
        self.window.refresh()
        self.window.show("items")

    def delete_item(self, item: Item) -> None:
        if not messagebox.askyesno(self.tr.t("msg.title_confirm"),
                                   self.tr.t("msg.confirm_delete", name=item.name), icon="warning"):
            return
        self.runner.cancel(item)
        self.state.items = [i for i in self.state.items if i.id != item.id]
        self.save()
        self.window.refresh()

    def save_settings(self) -> None:
        self.save()
        self.window.refresh()

    def set_language(self, code: str) -> None:
        if code == self.tr.language:
            return
        self.tr.set_language(code)
        self.state.settings.language = code
        self.save()
        self.window._build()

    def is_busy(self, item: Item) -> bool:
        """Only the (long, cancellable) project analysis changes the item card."""
        return f"{item.name}:static" in self.ops

    def _ensure_model(self, then) -> None:
        """Validate the model for real (load + 1 question) before any long job."""
        t = self.tr.t
        s = self.state.settings
        if not s.bot_token.strip():
            messagebox.showwarning(t("msg.title_error"), t("msg.need_settings"))
            self.open_setup()
            return
        self.checking, self.banner = True, ""
        self.window.update_ops()

        def done(_ctx, err):
            self.checking = False
            if err:
                self.banner = describe_error(self.tr, err)
                self.window.show("home")
                self.window.log(self.banner, error=True)
            else:
                s.validated_model = s.ollama_model
                then()
            self.window.refresh()
        run_async(self.window, self.runner.preflight, done)

    def toggle_monitoring(self) -> None:
        t = self.tr.t
        if self.runner.running:
            self.runner.stop()
            self.window.refresh()
        elif not any(i.enabled for i in self.state.items):
            messagebox.showinfo(t("msg.title_info"), t("msg.nothing_to_run"))
        else:
            self._ensure_model(self.runner.start)

    def analyze_now(self, item: Item) -> None:
        t = self.tr.t
        if not item.can_analyze_project:
            messagebox.showinfo(t("msg.title_info"), t("msg.no_project"))
            return

        def go() -> None:
            if self.runner.run_report_now(item):
                self.window.log(t("msg.analysis_queued", name=item.name))
        self._ensure_model(go)

    def cancel(self, item: Item) -> None:
        self.runner.cancel(item)
        self.window.log(self.tr.t("msg.cancelling", name=item.name))

    def download_demo(self) -> None:
        t = self.tr.t
        chosen = filedialog.askdirectory(parent=self.window, title=t("msg.demo_pick"))
        if not chosen:
            return
        try:
            path = export_demo_compose(Path(chosen) / "telegram-notifier-demo")
        except OSError as exc:
            messagebox.showerror(t("msg.title_error"), t("msg.demo_error", error=exc))
            return
        messagebox.showinfo(t("msg.title_info"), t("msg.demo_done", path=path.parent))

    def about(self) -> None:
        messagebox.showinfo(self.tr.t("menu.about"),
                            self.tr.t("msg.about", app=APP_NAME, version=__version__))

    # ---- events ---------------------------------------------------------------------
    def next_event(self) -> Event | None:
        try:
            return self._events.get_nowait()
        except queue.Empty:
            return None

    def handle_event(self, ev: Event, win: MainWindow) -> str:
        """Applies an event; returns 'structural' | 'progress' | '' so the window knows what to redraw."""
        t = self.tr.t
        key = f"{ev.item_name}:{ev.job}"
        if ev.kind is EventKind.BUSY:
            if ev.busy:
                self.ops[key] = {"item": ev.item_name, "job": ev.job, "done": 0, "total": 0,
                                 "label": "", "started": time.monotonic()}
            else:
                self.ops.pop(key, None)
            # log checks happen every few seconds: update in place instead of rebuilding the pages
            return "progress" if ev.job == "log" else "structural"
        if ev.kind is EventKind.PROGRESS:
            op = self.ops.get(key)
            if op:
                op.update(done=ev.args["done"], total=ev.args["total"], label=ev.args["label"])
            return "progress"
        if ev.kind is EventKind.FINDINGS:
            stamp = time.strftime("%Y-%m-%d %H:%M")
            for f in ev.findings:
                row = {"time": stamp, "item": ev.item_name, "finding": f.to_dict()}
                self.state.history.append(row)
                win.add_finding(row)
            self.state.history = self.state.history[-200:]
            self.save()
            return ""
        prefix = f"{ev.item_name}: " if ev.item_name else ""
        if ev.kind is EventKind.ERROR and ev.args.get("tg_code"):
            win.log(prefix + t("tg.err." + ev.args["tg_code"]) + f" ({ev.args['error']})", error=True)
            return ""
        if ev.kind is EventKind.ERROR:
            code = ev.args.get("code", "")
            text = t(ev.message, **ev.args)
            if code and code != "http":
                hint = t(f"llm.err.{code}")
                text = f"{hint} ({ev.args['error']})"
                self.banner = f"{ev.item_name}: {hint}"
            if ev.args.get("wait"):
                text += " — " + t("ev.retry_in", s=ev.args["wait"])
            win.log(prefix + text, error=True)
            return "structural"
        if ev.message == "ev.logs_checked" and not ev.args.get("n"):
            return ""
        win.log(prefix + t(ev.message, **ev.args), ok=ev.message in ("ev.report_done", "ev.notified"))
        if ev.message in ("ev.started", "ev.stopped"):
            self.banner = ""
            return "structural"
        return ""
