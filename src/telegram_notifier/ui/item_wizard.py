"""Guided creation/editing of an Item, step by step."""
from __future__ import annotations

import os
from tkinter import filedialog
from typing import Callable

import customtkinter as ctk

from ..domain.models import Item, Settings, is_chat_id
from ..domain.presets import LOG_PRESETS, STATIC_PRESETS
from ..i18n import Translator
from . import theme
from .components import Card, labeled_entry, muted, safe, secondary_button
from .wizard import Step, Wizard

FREQ_MINUTES = [None, 5, 15, 30, 60, 360, 1440]


class _State:
    """Shared widgets/values across steps."""
    def __init__(self, item: Item, settings: Settings) -> None:
        self.item = item
        self.settings = settings
        self.name = self.users = None
        self.use_logs = ctk.BooleanVar(value=item.monitors_logs or not (item.log_folder or item.project_folder))
        self.use_project = ctk.BooleanVar(value=item.can_analyze_project)
        self.log_folder = ctk.StringVar(value=item.log_folder)
        self.project_folder = ctk.StringVar(value=item.project_folder)
        self.log_rules = self.static_rules = self.freq = None
        self.freq_labels: list[tuple[str, int | None]] = []

    def build_item(self) -> Item:
        logs, prj = self.use_logs.get(), self.use_project.get()
        label = self.freq.get() if self.freq else ""
        minutes = dict(self.freq_labels).get(label)
        return Item(
            id=self.item.id, name=self.name.get().strip(), telegram_chat=self.users.get().strip(),
            log_folder=self.log_folder.get().strip() if logs else "",
            log_rules=self.log_rules.get("1.0", "end").strip() if logs else "",
            project_folder=self.project_folder.get().strip() if prj else "",
            static_rules=self.static_rules.get("1.0", "end").strip() if prj else "",
            report_frequency_minutes=minutes if prj else None,
            enabled=self.item.enabled,
        )


def _folder_row(parent, tr: Translator, label: str, var: ctk.StringVar) -> None:
    ctk.CTkLabel(parent, text=label, font=theme.font(13, "bold")).pack(anchor="w", pady=(10, 0))
    row = ctk.CTkFrame(parent, fg_color="transparent"); row.pack(anchor="w", pady=(4, 0))
    ctk.CTkEntry(row, textvariable=var, width=380).pack(side="left")
    def browse():
        chosen = filedialog.askdirectory(initialdir=var.get() or os.path.expanduser("~"))
        if chosen:
            var.set(chosen)
    secondary_button(row, tr.t("dlg.browse"), browse, width=110).pack(side="left", padx=8)


def _rules_box(parent, tr: Translator, label: str, hint: str, value: str, kind: str,
               presets: tuple[str, ...]) -> ctk.CTkTextbox:
    """Rules textbox with a picker of ready-made prompts. New items start with the first one."""
    ctk.CTkLabel(parent, text=label, font=theme.font(13, "bold")).pack(anchor="w", pady=(14, 0))
    names = {tr.t(f"preset.{kind}.{p}.name"): tr.t(f"preset.{kind}.{p}.text") for p in presets}
    current = value or next(iter(names.values()))
    custom = tr.t("preset.custom")
    box = ctk.CTkTextbox(parent, width=520, height=120, border_width=1, border_color=theme.BORDER,
                         wrap="word")

    def use(name: str) -> None:
        if name in names:
            box.delete("1.0", "end"); box.insert("1.0", names[name])

    row = ctk.CTkFrame(parent, fg_color="transparent"); row.pack(anchor="w", pady=(4, 0))
    ctk.CTkLabel(row, text=tr.t("preset.pick")).pack(side="left")
    menu = ctk.CTkOptionMenu(row, values=list(names), command=use, width=330)
    menu.set(next((n for n, text in names.items() if text == current), custom))
    menu.pack(side="left", padx=8)
    box.insert("1.0", current)
    box.pack(anchor="w", pady=(6, 0))
    box.bind("<KeyRelease>", lambda _e: menu.set(custom), add="+")
    muted(parent, hint, 520, font=theme.font(12)).pack(anchor="w")
    box.preset_menu, box.use_preset = menu, lambda n: (menu.set(n), use(n))
    return box


class BasicsStep(Step):
    title_key, subtitle_key = "iw.basics", "iw.basics_sub"
    def __init__(self, s: _State, tr: Translator) -> None: self.s, self.tr = s, tr
    def build(self, p) -> None:
        s, tr = self.s, self.tr
        s.name = labeled_entry(p, tr.t("dlg.name"), s.item.name, tr.t("dlg.name_hint"))
        users = s.item.telegram_chat or s.settings.default_chat
        s.users = labeled_entry(p, tr.t("dlg.users"), users, tr.t("dlg.users_hint"))
    def validate(self):
        if not self.s.name.get().strip():
            return self.tr.t("err.name_required")
        chat = self.s.users.get().strip()
        if not chat:
            return self.tr.t("err.users_required")
        if not is_chat_id(chat):
            return self.tr.t("err.user_invalid")


class ScopeStep(Step):
    title_key, subtitle_key = "iw.scope", "iw.scope_sub"
    def __init__(self, s: _State, tr: Translator) -> None: self.s, self.tr = s, tr
    def build(self, p) -> None:
        for var, title, desc in ((self.s.use_logs, "iw.scope_logs", "iw.scope_logs_desc"),
                                 (self.s.use_project, "iw.scope_project", "iw.scope_project_desc")):
            card = Card(p); card.pack(fill="x", pady=8)
            ctk.CTkSwitch(card, text=self.tr.t(title), variable=var, font=theme.font(15, "bold")
                          ).pack(anchor="w", padx=16, pady=(14, 2))
            muted(card, self.tr.t(desc), 520).pack(anchor="w", padx=16, pady=(0, 14))
    def validate(self):
        if not (self.s.use_logs.get() or self.s.use_project.get()):
            return self.tr.t("err.nothing_to_monitor")


class LogsStep(Step):
    title_key, subtitle_key = "iw.logs", "iw.logs_sub"
    def __init__(self, s: _State, tr: Translator) -> None: self.s, self.tr = s, tr
    def skip(self) -> bool: return not self.s.use_logs.get()
    def build(self, p) -> None:
        s, tr = self.s, self.tr
        _folder_row(p, tr, tr.t("dlg.log_folder"), s.log_folder)
        s.log_rules = _rules_box(p, tr, tr.t("dlg.log_rules"), tr.t("dlg.log_rules_hint"), s.item.log_rules, "log", LOG_PRESETS)
    def validate(self):
        s, tr = self.s, self.tr
        if not s.log_folder.get().strip() or not s.log_rules.get("1.0", "end").strip():
            return tr.t("err.log_pair")
        if not os.path.isdir(s.log_folder.get().strip()):
            return tr.t("err.folder_missing", path=s.log_folder.get())


class ProjectStep(Step):
    title_key, subtitle_key = "iw.project", "iw.project_sub"
    def __init__(self, s: _State, tr: Translator) -> None: self.s, self.tr = s, tr
    def skip(self) -> bool: return not self.s.use_project.get()
    def build(self, p) -> None:
        s, tr = self.s, self.tr
        _folder_row(p, tr, tr.t("dlg.project_folder"), s.project_folder)
        s.static_rules = _rules_box(p, tr, tr.t("dlg.static_rules"), tr.t("dlg.static_rules_hint"), s.item.static_rules, "static", STATIC_PRESETS)
        ctk.CTkLabel(p, text=tr.t("dlg.frequency"), font=theme.font(13, "bold")).pack(anchor="w", pady=(14, 0))
        s.freq_labels = [(tr.t("freq.manual") if m is None else tr.t("val.every", n=m), m) for m in FREQ_MINUTES]
        cur = s.item.report_frequency_minutes
        if cur and cur not in FREQ_MINUTES:
            s.freq_labels.append((tr.t("val.every", n=cur), cur))
        s.freq = ctk.CTkOptionMenu(p, values=[l for l, _ in s.freq_labels], width=260)
        s.freq.set(next(l for l, m in s.freq_labels if m == cur))
        s.freq.pack(anchor="w", pady=(4, 0))
        muted(p, tr.t("dlg.frequency_hint"), 520, font=theme.font(12)).pack(anchor="w")
    def validate(self):
        s, tr = self.s, self.tr
        if not s.project_folder.get().strip() or not s.static_rules.get("1.0", "end").strip():
            return tr.t("err.static_pair")
        if not os.path.isdir(s.project_folder.get().strip()):
            return tr.t("err.folder_missing", path=s.project_folder.get())


class ReviewStep(Step):
    title_key, subtitle_key = "iw.review", "iw.review_sub"
    def __init__(self, s: _State, tr: Translator) -> None:
        self.s, self.tr, self.label = s, tr, None
    def build(self, p) -> None:
        card = Card(p); card.pack(fill="x", pady=8)
        self.label = ctk.CTkLabel(card, text="", justify="left", anchor="w", wraplength=540, font=theme.font(14))
        self.label.pack(anchor="w", padx=18, pady=18)
    def on_enter(self) -> None:
        item, tr, s = self.s.build_item(), self.tr, self.s.settings
        lines = [tr.t("iw.sum_users", users=item.telegram_chat)]
        if item.monitors_logs:
            lines.append(tr.t("iw.sum_logs", folder=item.log_folder, n=s.poll_interval_seconds))
        if item.can_analyze_project:
            lines.append(tr.t("iw.sum_project", folder=item.project_folder))
            lines.append(tr.t("iw.sum_every", n=item.report_frequency_minutes) if item.has_scheduled_report
                         else tr.t("iw.sum_manual"))
        self.label.configure(text=safe("\n\n".join(lines)))
    def validate(self):
        errors = self.s.build_item().validate()
        return "\n".join(self.tr.t(k) for k in errors) if errors else None


def open_item_wizard(master, tr: Translator, settings: Settings, item: Item | None,
                     on_save: Callable[[Item], None]) -> Wizard:
    state = _State(item or Item(), settings)
    steps = [BasicsStep(state, tr), ScopeStep(state, tr), LogsStep(state, tr),
             ProjectStep(state, tr), ReviewStep(state, tr)]
    return Wizard(master, tr, tr.t("dlg.item.edit" if item else "dlg.item.new"), steps,
                  lambda: on_save(state.build_item()), finish_key="dlg.save")
