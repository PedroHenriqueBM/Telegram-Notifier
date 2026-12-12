"""Main window: sidebar navigation + pages. Pure presentation; decisions live in the controller."""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

import customtkinter as ctk

from ..domain.models import Item
from ..i18n.translator import LANGUAGES
from . import theme
from .components import (Card, Tooltip, badge, heading, muted, primary_button, safe,
                         secondary_button)
from .panels import OllamaPanel, TelegramPanel

if TYPE_CHECKING:
    from ..app import AppController

PAGES = ("home", "items", "findings", "activity", "settings")
NAV_ICON = {"home": "⌂", "items": "☰", "findings": "⚑", "activity": "≋", "settings": "⚙"}


def fmt_progress(done: int, total: int) -> str:
    return f"{done}/{total} · {int(done * 100 / total)}%" if total else "…"


def clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class OpRow(ctk.CTkFrame):
    """Progress row updated in place (no rebuild, so nothing flickers)."""

    def __init__(self, master, t, op: dict) -> None:
        super().__init__(master, fg_color="transparent")
        self.t = t
        head = ctk.CTkFrame(self, fg_color="transparent"); head.pack(fill="x")
        self.title = ctk.CTkLabel(head, text=safe(f"{op['item']} · {t('job.' + op['job'])}"),
                                  font=theme.font(13, "bold"), anchor="w")
        self.title.pack(side="left")
        self.stats = ctk.CTkLabel(head, text="", text_color=theme.MUTED, font=theme.font(12))
        self.stats.pack(side="right")
        self.bar = ctk.CTkProgressBar(self, height=10); self.bar.pack(fill="x", pady=(4, 2))
        self.file = muted(self, "", 700, font=theme.font(12)); self.file.pack(anchor="w")
        self._indeterminate = False
        self.update_op(op)

    def destroy(self) -> None:
        self.bar.stop()          # cancel the animation callback before the canvas goes away
        super().destroy()

    def update_op(self, op: dict) -> None:
        elapsed = int(time.monotonic() - op["started"])
        self.stats.configure(text=f"{fmt_progress(op['done'], op['total'])}   ·   {elapsed // 60}:{elapsed % 60:02d}")
        if op["total"]:
            if self._indeterminate:
                self.bar.stop(); self.bar.configure(mode="determinate"); self._indeterminate = False
            self.bar.set(op["done"] / op["total"])
        elif not self._indeterminate:
            self.bar.configure(mode="indeterminate"); self.bar.start(); self._indeterminate = True
        self.file.configure(text=safe(self.t("ev.analyzing", file=op["label"])) if op["label"] else "")


class MainWindow(ctk.CTk):
    def __init__(self, controller: "AppController") -> None:
        super().__init__()
        self.c = controller
        theme.apply_appearance(self.c.state.settings.appearance)
        self.geometry("1180x760")
        self.minsize(980, 640)
        self.protocol("WM_DELETE_WINDOW", self.c.quit)
        self.current = "home"
        self._build()
        self.bind("<Control-n>", lambda _e: self.c.new_item())
        self.bind("<Control-comma>", lambda _e: self.show("settings"))
        self.after(200, self._pump)

    @property
    def t(self):
        return self.c.tr.t

    # ---- construction ----------------------------------------------------------------
    def _build(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        self.title(self.t("app.title"))
        self._settings_built = False
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color=theme.SURFACE, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1); self.content.grid_columnconfigure(0, weight=1)
        self._build_statusbar()
        self.pages: dict[str, ctk.CTkFrame] = {}
        for name in PAGES:
            frame = ctk.CTkFrame(self.content, fg_color="transparent")
            frame.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = frame
        self._create_scroll_pages()
        self._timer_labels = {}
        self._build_activity()
        self._finding_count = 0
        self._build_findings()
        self.refresh()
        self.show(self.current)

    def _create_scroll_pages(self) -> None:
        self.home_scroll = ctk.CTkScrollableFrame(self.pages["home"], fg_color="transparent")
        self.home_scroll.pack(fill="both", expand=True, padx=24, pady=20)
        items = self.pages["items"]
        head = ctk.CTkFrame(items, fg_color="transparent"); head.pack(fill="x", padx=24, pady=(20, 8))
        heading(head, self.t("nav.items"), 26).pack(side="left")
        primary_button(head, "＋ " + self.t("tb.new"), self.c.new_item, width=150).pack(side="right")
        self.items_scroll = ctk.CTkScrollableFrame(items, fg_color="transparent")
        self.items_scroll.pack(fill="both", expand=True, padx=24, pady=(0, 16))

    def _build_sidebar(self) -> None:
        bar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=theme.SIDEBAR)
        bar.grid(row=0, column=0, sticky="nsw")
        bar.grid_propagate(False)
        ctk.CTkLabel(bar, text="✈  " + self.t("app.title"), font=theme.font(18, "bold"),
                     anchor="w").pack(fill="x", padx=18, pady=(22, 18))
        self.nav: dict[str, ctk.CTkButton] = {}
        for name in PAGES:
            b = ctk.CTkButton(bar, text=f" {NAV_ICON[name]}   {self.t('nav.' + name)}", anchor="w", height=40,
                              fg_color="transparent", text_color=("#111827", "#f9fafb"),
                              hover_color=theme.SURFACE, corner_radius=8, font=theme.font(14),
                              command=lambda n=name: self.show(n))
            b.pack(fill="x", padx=12, pady=2)
            self.nav[name] = b
        spacer = ctk.CTkFrame(bar, fg_color="transparent"); spacer.pack(fill="both", expand=True)
        secondary_button(bar, self.t("tb.demo"), self.c.download_demo).pack(fill="x", padx=14, pady=(0, 8))
        Tooltip(bar.winfo_children()[-1], self.t("tip.demo"))
        seg = ctk.CTkSegmentedButton(bar, values=[c.upper() for c in LANGUAGES],
                                     command=lambda v: self.c.set_language(v.lower()))
        seg.set(self.c.tr.language.upper())
        seg.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkButton(bar, text=self.t("menu.about"), fg_color="transparent", text_color=theme.MUTED,
                      hover_color=theme.SURFACE, command=self.c.about, height=28).pack(pady=(0, 14))

    def _build_statusbar(self) -> None:
        bar = ctk.CTkFrame(self.content, height=34, corner_radius=0, fg_color=theme.SIDEBAR)
        bar.grid(row=1, column=0, sticky="ew")
        self.status = ctk.CTkLabel(bar, text="", anchor="w", font=theme.font(12))
        self.status.pack(side="left", padx=14, pady=6)
        self.status_bar = ctk.CTkProgressBar(bar, width=220, height=8)
        self.status_pct = ctk.CTkLabel(bar, text="", font=theme.font(12))

    def show(self, name: str) -> None:
        self.current = name
        self.pages[name].tkraise()
        for n, b in self.nav.items():
            b.configure(fg_color=theme.ACCENT if n == name else "transparent",
                        text_color="#ffffff" if n == name else ("#111827", "#f9fafb"))
        if name == "settings" and not getattr(self, "_settings_built", False):
            self._build_settings()

    # ---- page: home ----------------------------------------------------------------------
    def _build_home(self) -> None:
        scroll = self.home_scroll
        for w in scroll.winfo_children():
            w.destroy()
        self._timer_labels = {}
        heading(scroll, self.t("home.title"), 26).pack(anchor="w")
        muted(scroll, self.t("home.sub"), 700).pack(anchor="w", pady=(2, 16))

        s = self.c.state.settings
        steps = [
            (self.t("home.step_model"), bool(s.ollama_model and s.validated_model == s.ollama_model),
             self.t("home.do_model"), lambda: self.c.open_setup()),
            (self.t("home.step_telegram"), bool(s.bot_token and s.default_chat),
             self.t("home.do_telegram"), lambda: self.c.open_setup()),
            (self.t("home.step_item"), bool(self.c.state.items),
             self.t("home.do_item"), self.c.new_item),
            (self.t("home.step_run"), self.c.runner.running,
             self.t("home.do_run"), self.c.toggle_monitoring),
        ]
        card = Card(scroll); card.pack(fill="x", pady=6)
        ctk.CTkLabel(card, text=self.t("home.checklist"), font=theme.font(16, "bold")).pack(anchor="w", padx=18, pady=(14, 6))
        highlighted = False
        for text, done, action_label, action in steps:
            row = ctk.CTkFrame(card, fg_color="transparent"); row.pack(fill="x", padx=18, pady=4)
            ctk.CTkLabel(row, text="✔" if done else "○", width=26, font=theme.font(18, "bold"),
                         text_color=theme.SUCCESS if done else theme.MUTED).pack(side="left")
            ctk.CTkLabel(row, text=text, anchor="w", font=theme.font(14),
                         text_color=theme.MUTED if done else ("#111827", "#f9fafb")).pack(side="left", padx=6)
            if not done:
                btn = (primary_button if not highlighted else secondary_button)(row, action_label, action, width=190)
                btn.pack(side="right")
                highlighted = True
        ctk.CTkFrame(card, height=8, fg_color="transparent").pack()

        ops = Card(scroll); ops.pack(fill="x", pady=10)
        top = ctk.CTkFrame(ops, fg_color="transparent"); top.pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(top, text=self.t("home.ops"), font=theme.font(16, "bold")).pack(side="left")
        self.run_btn = primary_button(top, "", self.c.toggle_monitoring, width=200)
        self.run_btn.pack(side="right")
        self.ops_box = ctk.CTkFrame(ops, fg_color="transparent"); self.ops_box.pack(fill="x", padx=18, pady=(0, 14))
        self.update_ops()

        nxt = Card(scroll); nxt.pack(fill="x", pady=10)
        ctk.CTkLabel(nxt, text=self.t("home.next_runs"), font=theme.font(16, "bold")).pack(anchor="w", padx=18, pady=(14, 4))
        scheduled = [i for i in self.c.state.items if i.enabled and (i.monitors_logs or i.has_scheduled_report)]
        if not scheduled:
            muted(nxt, self.t("home.no_schedule")).pack(anchor="w", padx=18, pady=(0, 14))
        for item in scheduled:
            row = ctk.CTkFrame(nxt, fg_color="transparent"); row.pack(fill="x", padx=18, pady=3)
            ctk.CTkLabel(row, text=safe(item.name), font=theme.font(13, "bold"), width=180, anchor="w").pack(side="left", anchor="n")
            lbl = ctk.CTkLabel(row, text="", anchor="w", justify="left"); lbl.pack(side="left")
            self._timer_labels[f"home:{item.id}"] = lbl
        ctk.CTkFrame(nxt, height=10, fg_color="transparent").pack()

    def schedule_text(self, item: Item) -> str:
        """Countdown to the next run and time since the last one, one line per job."""
        lines = []
        for kind, busy, wait, last in self.c.runner.schedule(item):
            if busy:
                state = self.t("timer.running")
            elif wait is not None:
                state = self.t("timer.in", t=clock(wait))
            else:
                state = self.t("timer.stopped")
            if last is not None:
                state += "  ·  " + self.t("timer.last", t=clock(last))
            lines.append(f"{self.t('job.' + kind)}: {state}")
        return "\n".join(lines) or self.t("timer.manual")

    def update_timers(self) -> None:
        """Refreshes the countdowns in place (Home card and item cards)."""
        items = {i.id: i for i in self.c.state.items}
        pairs = [(label, items.get(key.split(":", 1)[1]))
                 for key, label in getattr(self, "_timer_labels", {}).items()]
        for label, item in pairs + getattr(self, "_item_timers", []):
            if item is not None and label.winfo_exists():
                text = self.schedule_text(item)
                if label.cget("text") != text:
                    label.configure(text=text)

    def update_ops(self) -> None:
        """Live operations: static parts re-rendered on state change, bars updated in place."""
        if not hasattr(self, "ops_box") or not self.ops_box.winfo_exists():
            return
        running = self.c.runner.running
        self.run_btn.configure(text=self.t("tb.stop" if running else "tb.start"),
                               fg_color=theme.DANGER if running else theme.ACCENT,
                               hover_color=theme.DANGER if running else theme.ACCENT_HOVER,
                               state="disabled" if self.c.checking else "normal")
        sig = (bool(self.c.checking), self.c.banner, running, tuple(self.c.ops))
        if sig != getattr(self, "_ops_sig", None):
            self._ops_sig = sig
            for w in self.ops_box.winfo_children():
                w.destroy()
            self._home_rows: dict[str, OpRow] = {}
            if self.c.checking:
                muted(self.ops_box, self.t("home.checking_model")).pack(anchor="w", pady=4)
                bar = ctk.CTkProgressBar(self.ops_box, mode="indeterminate"); bar.pack(fill="x", pady=4); bar.start()
            if self.c.banner:
                ctk.CTkLabel(self.ops_box, text=safe(self.c.banner), text_color=theme.DANGER, wraplength=700,
                             justify="left", anchor="w").pack(anchor="w", pady=4)
            if not self.c.ops and not self.c.checking:
                muted(self.ops_box, self.t("home.idle_running" if running else "home.idle")).pack(anchor="w", pady=4)
            for key, op in self.c.ops.items():
                row = OpRow(self.ops_box, self.t, op); row.pack(fill="x", pady=5)
                self._home_rows[key] = row
        for key, row in getattr(self, "_home_rows", {}).items():
            if key in self.c.ops:
                row.update_op(self.c.ops[key])
        for key, row in getattr(self, "_item_rows", {}).items():
            if key in self.c.ops and row.winfo_exists():
                row.update_op(self.c.ops[key])

    # ---- page: items -------------------------------------------------------------------------
    def _build_items(self) -> None:
        scroll = self.items_scroll
        for w in scroll.winfo_children():
            w.destroy()
        self._timer_labels: dict[str, ctk.CTkLabel] = getattr(self, "_timer_labels", {})
        for key in [k for k in self._timer_labels if k.startswith("item:")]:
            del self._timer_labels[key]
        self._item_rows: dict[str, OpRow] = {}
        if not self.c.state.items:
            card = Card(scroll); card.pack(fill="x", pady=20)
            ctk.CTkLabel(card, text=self.t("items.empty_title"), font=theme.font(18, "bold")).pack(pady=(26, 4))
            muted(card, self.t("items.empty"), 520).pack()
            primary_button(card, self.t("tb.new"), self.c.new_item, width=180).pack(pady=(14, 26))
            return
        self._item_rows: dict[str, OpRow] = {}
        self._item_timers: list = []
        for item in self.c.state.items:
            self._item_card(scroll, item)

    def _item_card(self, parent, item: Item) -> None:
        card = Card(parent); card.pack(fill="x", pady=7)
        top = ctk.CTkFrame(card, fg_color="transparent"); top.pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(top, text=safe(item.name), font=theme.font(17, "bold")).pack(side="left")
        busy = self.c.is_busy(item)
        if not item.enabled:
            badge(top, self.t("val.disabled"), (theme.BORDER, theme.MUTED)).pack(side="left", padx=10)
        elif busy:
            badge(top, self.t("val.working"), theme.SEVERITY["medium"]).pack(side="left", padx=10)
        elif self.c.runner.running:
            badge(top, self.t("val.watching"), theme.SEVERITY["low"]).pack(side="left", padx=10)
        chips = ctk.CTkFrame(card, fg_color="transparent"); chips.pack(fill="x", padx=18)
        if item.monitors_logs:
            badge(chips, self.t("chip.logs"), theme.SEVERITY["info"]).pack(side="left", padx=(0, 6))
        if item.can_analyze_project:
            badge(chips, self.t("chip.project"), theme.SEVERITY["info"]).pack(side="left", padx=(0, 6))
            badge(chips, self.t("val.every", n=item.report_frequency_minutes) if item.has_scheduled_report
                  else self.t("val.manual"), theme.SEVERITY["info"]).pack(side="left", padx=(0, 6))
        muted(card, safe(self.t("item.notify", users=item.telegram_chat)), 700,
              font=theme.font(12)).pack(anchor="w", padx=18, pady=(6, 0))
        timer = muted(card, self.schedule_text(item), 700, font=theme.font(12))
        timer.pack(anchor="w", padx=18, pady=(2, 0))
        self._item_timers.append((timer, item))
        for key, op in self.c.ops.items():
            if op["item"] == item.name:
                row = OpRow(card, self.t, op); row.pack(fill="x", padx=18, pady=4)
                self._item_rows[key] = row
        btns = ctk.CTkFrame(card, fg_color="transparent"); btns.pack(fill="x", padx=18, pady=(8, 14))
        secondary_button(btns, self.t("tb.edit"), lambda i=item: self.c.edit_item(i), width=90).pack(side="left")
        if item.can_analyze_project:
            if busy:
                secondary_button(btns, self.t("tb.cancel"), lambda i=item: self.c.cancel(i), width=120).pack(side="left", padx=6)
            else:
                secondary_button(btns, self.t("tb.analyze"), lambda i=item: self.c.analyze_now(i), width=190).pack(side="left", padx=6)
        secondary_button(btns, self.t("tb.delete"), lambda i=item: self.c.delete_item(i), width=90,
                         ).pack(side="right")

    # ---- page: findings / activity -------------------------------------------------------------------
    def _build_findings(self) -> None:
        page = self.pages["findings"]
        head = ctk.CTkFrame(page, fg_color="transparent"); head.pack(fill="x", padx=24, pady=(20, 8))
        heading(head, self.t("nav.findings"), 26).pack(side="left")
        self.findings_box = ctk.CTkScrollableFrame(page, fg_color="transparent")
        self.findings_box.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self._finding_cards: list = []
        self.findings_empty = muted(self.findings_box, self.t("findings.empty"))
        self.findings_empty.pack(pady=30)
        for row in self.c.state.history[-100:]:
            self.add_finding(row, top=False)

    def add_finding(self, row: dict, top: bool = True) -> None:
        f = row["finding"]
        self.findings_empty.pack_forget()
        card = Card(self.findings_box)
        kw = {"before": self._finding_cards[0]} if top and self._finding_cards else {}
        card.pack(fill="x", pady=5, **kw)
        self._finding_cards.insert(0, card) if top else self._finding_cards.append(card)
        head = ctk.CTkFrame(card, fg_color="transparent"); head.pack(fill="x", padx=16, pady=(12, 0))
        badge(head, self.t(f"sev.{f['severity']}").upper(), theme.SEVERITY[f["severity"]]).pack(side="left")
        ctk.CTkLabel(head, text=safe(f["title"]), font=theme.font(14, "bold"), anchor="w").pack(side="left", padx=10)
        ctk.CTkLabel(head, text=safe(f"{row['item']} · {row['time']}"), text_color=theme.MUTED,
                     font=theme.font(11)).pack(side="right")
        muted(card, "" + f["location"], 760, font=theme.font(12)).pack(anchor="w", padx=16)
        if f["description"]:
            muted(card, safe(f["description"]), 760).pack(anchor="w", padx=16, pady=(4, 0))
        if f["recommendation"]:
            ctk.CTkLabel(card, text="✔ " + safe(f["recommendation"]), text_color=theme.SUCCESS, wraplength=760,
                         justify="left", anchor="w").pack(anchor="w", padx=16, pady=(4, 0))
        ctk.CTkFrame(card, height=10, fg_color="transparent").pack()

    def _build_activity(self) -> None:
        page = self.pages["activity"]
        head = ctk.CTkFrame(page, fg_color="transparent"); head.pack(fill="x", padx=24, pady=(20, 8))
        heading(head, self.t("nav.activity"), 26).pack(side="left")
        self.activity = ctk.CTkTextbox(page, state="disabled", wrap="word", font=ctk.CTkFont(family="monospace", size=12))
        self.activity.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.activity._textbox.tag_config("error", foreground="#ef4444")
        self.activity._textbox.tag_config("ok", foreground="#22c55e")
        for stamp, text, kind in self.c.activity_log[-300:]:
            self._write_log(stamp, text, kind)

    def log(self, text: str, error: bool = False, ok: bool = False) -> None:
        kind = "error" if error else "ok" if ok else ""
        stamp = time.strftime("%H:%M:%S")
        self.c.activity_log.append((stamp, text, kind))
        self._write_log(stamp, text, kind)

    def _write_log(self, stamp: str, text: str, kind: str) -> None:
        self.activity.configure(state="normal")
        self.activity._textbox.insert("end", safe(f"[{stamp}] {text}\n"), kind)
        self.activity._textbox.see("end")
        self.activity.configure(state="disabled")

    # ---- page: settings --------------------------------------------------------------------------
    def _build_settings(self) -> None:
        self._settings_built = True
        s = self.c.state.settings
        page = self.pages["settings"]
        scroll = ctk.CTkScrollableFrame(page, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=24, pady=20)
        heading(scroll, self.t("nav.settings"), 26).pack(anchor="w")
        card = Card(scroll); card.pack(fill="x", pady=8)
        ctk.CTkLabel(card, text=" Ollama", font=theme.font(16, "bold")).pack(anchor="w", padx=18, pady=(14, 0))
        self.ollama_panel = OllamaPanel(card, self.c.tr, s); self.ollama_panel.pack(fill="x", padx=18, pady=(0, 14))
        card = Card(scroll); card.pack(fill="x", pady=8)
        ctk.CTkLabel(card, text="✈  Telegram", font=theme.font(16, "bold")).pack(anchor="w", padx=18, pady=(14, 0))
        self.tg_panel = TelegramPanel(card, self.c.tr, s); self.tg_panel.pack(fill="x", padx=18, pady=(0, 14))
        card = Card(scroll); card.pack(fill="x", pady=8)
        inner = ctk.CTkFrame(card, fg_color="transparent"); inner.pack(fill="x", padx=18, pady=14)
        ctk.CTkLabel(inner, text=self.t("set.poll"), font=theme.font(13, "bold")).pack(anchor="w")
        self.poll = ctk.CTkEntry(inner, width=100); self.poll.insert(0, str(s.poll_interval_seconds)); self.poll.pack(anchor="w", pady=4)
        ctk.CTkLabel(inner, text=self.t("set.appearance"), font=theme.font(13, "bold")).pack(anchor="w", pady=(10, 0))
        self.appearance = ctk.CTkOptionMenu(inner, values=[self.t("app.system"), self.t("app.light"), self.t("app.dark")], width=180)
        self.appearance.set({"system": self.t("app.system"), "light": self.t("app.light"), "dark": self.t("app.dark")}[s.appearance])
        self.appearance.pack(anchor="w", pady=4)
        self.settings_error = ctk.CTkLabel(scroll, text="", text_color=theme.DANGER); self.settings_error.pack(anchor="w")
        primary_button(scroll, self.t("dlg.save"), self._save_settings, width=160).pack(anchor="w", pady=8)

    def _save_settings(self) -> None:
        try:
            poll = int(self.poll.get())
            if poll < 5:
                raise ValueError
        except ValueError:
            self.settings_error.configure(text=self.t("err.number")); return
        self.settings_error.configure(text="")
        mode = {self.t("app.system"): "system", self.t("app.light"): "light", self.t("app.dark"): "dark"}[self.appearance.get()]
        s = self.c.state.settings
        self.ollama_panel.apply(s); self.tg_panel.apply(s)
        s.poll_interval_seconds, s.appearance = poll, mode
        if s.validated_model != s.ollama_model:
            s.validated_model = ""
        theme.apply_appearance(mode)
        self.c.save_settings()
        self.log(self.t("status.saved"), ok=True)

    # ---- refresh --------------------------------------------------------------------------------------
    def refresh(self) -> None:
        self._ops_sig = None
        self._build_home()
        self._build_items()
        self._update_status()

    def _update_status(self) -> None:
        c = self.c
        text = self.t("status.running", n=c.state.settings.poll_interval_seconds) if c.runner.running else self.t("status.stopped")
        text += "   ·   " + self.t("status.items", n=len(c.state.items))
        self.status.configure(text=text)
        self.update_progress_bar()

    def update_progress_bar(self) -> None:
        op = next(iter(self.c.ops.values()), None)
        if not op:
            self.status_bar.pack_forget(); self.status_pct.pack_forget(); return
        self.status_pct.pack(side="right", padx=14)
        self.status_bar.pack(side="right", padx=4)
        if op["total"]:
            self.status_bar.stop(); self.status_bar.configure(mode="determinate")
            self.status_bar.set(op["done"] / op["total"])
        else:
            self.status_bar.configure(mode="indeterminate"); self.status_bar.start()
        self.status_pct.configure(text=safe(f"{op['item']}: {fmt_progress(op['done'], op['total'])}"))

    # ---- event pump (background thread -> UI thread) --------------------------------------------------------
    def _pump(self) -> None:
        structural = progress = False
        while (ev := self.c.next_event()) is not None:
            kind = self.c.handle_event(ev, self)
            structural |= kind == "structural"
            progress |= kind in ("progress", "structural")
        if structural:
            self.refresh()
        elif progress or self.c.ops:
            self.update_ops(); self.update_progress_bar()
        self.update_timers()
        self.after(250, self._pump)
