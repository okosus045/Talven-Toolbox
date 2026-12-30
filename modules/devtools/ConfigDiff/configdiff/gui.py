"""Desktop structural diff table; only redacted previews are displayed/exported."""
from __future__ import annotations

import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import compare_files, Report, ConfigError

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#121b24", "#1c2b38", "#0f1721", "#edf3f9", "#a4b7c8", "#83c8ff", "#304556"
ADDED, REMOVED, WARN = "#77d9a8", "#ff9c9b", "#ffd08a"
FONT = "Segoe UI"


class ConfigDiffWindow:
    def __init__(self, window, old=None, new=None):
        self.window = window
        self.window.title("ConfigDiff")
        self.window.geometry("1120x735")
        self.window.minsize(760, 560)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.stop = Event()
        self.report: Report | None = None
        self.running = False
        self.rows = {}
        self.old = tk.StringVar(value=str(old or ""))
        self.new = tk.StringVar(value=str(new or ""))
        self.old_format = tk.StringVar(value="Auto")
        self.new_format = tk.StringVar(value="Auto")
        self.paths_only = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Select two local UTF-8 configuration files.")
        self.added = tk.StringVar(value="—")
        self.removed = tk.StringVar(value="—")
        self.changed = tk.StringVar(value="—")
        self.redacted = tk.StringVar(value="—")
        self.filter = tk.StringVar(value="")
        self.kind = tk.StringVar(value="All changes")
        self.detail = tk.StringVar(value="Select a change to inspect its redacted evidence.")

        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT, fieldbackground=FIELD,
                        bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("Muted.TLabel", foreground=MUTED, background=BG)
        style.configure("Card.TLabel", foreground=TEXT, background=PANEL)
        style.configure("CardMuted.TLabel", foreground=MUTED, background=PANEL)
        style.configure("TEntry", padding=8, foreground=TEXT, insertcolor=TEXT)
        style.configure("TButton", padding=(12, 9), background=LINE, foreground=TEXT, borderwidth=0)
        style.map("TButton", background=[("active", "#405c72"), ("disabled", PANEL)],
                  foreground=[("disabled", "#748396")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#10232b", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#b2dbff"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                        bordercolor=LINE, rowheight=31, font=(FONT, 10))
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, padding=(8, 8),
                        font=(FONT, 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#304d65")])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="ConfigDiff", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="STRUCTURAL COMPARISON   /   0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Compare meaningful settings, not formatting differences.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        controls = ttk.Frame(main, style="Card.TFrame", padding=(12, 10))
        controls.pack(fill="x")
        controls.columnconfigure(1, weight=1)
        self.inputs = []
        for i, (label, var, fmt) in enumerate([("Before", self.old, self.old_format), ("After", self.new, self.new_format)]):
            ttk.Label(controls, text=label, style="Card.TLabel", font=(FONT, 10, "bold")).grid(row=i, column=0, sticky="w", padx=(0, 12), pady=4)
            entry = ttk.Entry(controls, textvariable=var)
            entry.grid(row=i, column=1, sticky="ew", pady=4)
            browse = ttk.Button(controls, text="Browse…", command=lambda v=var: self.browse(v))
            browse.grid(row=i, column=2, padx=8)
            box = ttk.Combobox(controls, textvariable=fmt, values=["Auto", "JSON", "TOML", "INI"], state="readonly", width=9)
            box.grid(row=i, column=3, sticky="e")
            self.inputs.extend((entry, browse, box))

        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=10)
        self.start_button = ttk.Button(actions, text="Compare", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(actions, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=8)
        self.paths_button = ttk.Checkbutton(actions, text="Mask every value (paths only)", variable=self.paths_only)
        self.paths_button.pack(side="left", padx=6)
        self.progress = ttk.Progressbar(actions, mode="indeterminate", length=90)
        self.progress.pack(side="right")
        self.export_button = ttk.Button(actions, text="Export redacted JSON", command=self.export, state="disabled")
        self.export_button.pack(side="right", padx=8)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=(0, 10))
        for col, (title, var) in enumerate([("ADDED", self.added), ("REMOVED", self.removed), ("CHANGED", self.changed), ("REDACTED", self.redacted)]):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(12, 8))
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            cards.columnconfigure(col, weight=1)
            ttk.Label(card, text=title, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Card.TLabel", font=(FONT, 19, "bold")).pack(anchor="w")

        tools = ttk.Frame(main)
        tools.pack(fill="x", pady=(0, 6))
        ttk.Label(tools, text="Changes", font=(FONT, 14, "bold")).pack(side="left")
        ttk.Entry(tools, width=20, textvariable=self.filter).pack(side="right")
        ttk.Label(tools, text="Filter path", style="Muted.TLabel").pack(side="right", padx=6)
        ttk.Combobox(tools, textvariable=self.kind, state="readonly", values=["All changes", "Added", "Removed", "Changed", "Redacted"],
                     width=13).pack(side="right", padx=8)

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_frame, show="headings", columns=("kind", "path", "before", "after"), selectmode="browse", height=5)
        for key, title, width in [("kind", "Change", 105), ("path", "JSON pointer", 300), ("before", "Before", 255), ("after", "After", 255)]:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=85, stretch=(key != "kind"))
        sy = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        sx = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.tag_configure("added", foreground=ADDED)
        self.table.tag_configure("removed", foreground=REMOVED)
        self.table.tag_configure("redacted", foreground=WARN)
        self.table.bind("<<TreeviewSelect>>", self.inspect)
        self.table.bind("<Control-c>", self.copy_change)

        details = ttk.Frame(main, style="Card.TFrame", padding=(12, 8))
        details.pack(fill="x", pady=(10, 4))
        label = ttk.Label(details, textvariable=self.detail, style="CardMuted.TLabel", wraplength=950)
        label.pack(fill="x")
        details.bind("<Configure>", lambda e: label.configure(wraplength=max(200, e.width - 30)))
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(4, 0))

        for variable in (self.filter, self.kind):
            variable.trace_add("write", lambda *_: self.render_rows())
        window.bind("<Escape>", lambda _: self.cancel())
        window.protocol("WM_DELETE_WINDOW", self.close)

    def browse(self, variable):
        path = filedialog.askopenfilename(parent=self.window, filetypes=[("Config files", "*.json *.toml *.ini *.cfg *.conf"), ("All files", "*")])
        if path:
            variable.set(path)

    def start(self):
        if self.running:
            return
        old, new = self.old.get().strip(), self.new.get().strip()
        if not old or not new:
            messagebox.showwarning("ConfigDiff", "Select both config files.", parent=self.window)
            return
        old_format = None if self.old_format.get() == "Auto" else self.old_format.get().lower()
        new_format = None if self.new_format.get() == "Auto" else self.new_format.get().lower()
        paths_only = self.paths_only.get()
        self.report = None
        self.render_rows()
        self.detail.set("Comparing parsed structures…")
        self.running = True
        self.stop.clear()
        for widget in self.inputs + [self.start_button, self.paths_button, self.export_button]:
            widget.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.start(14)
        self.status.set("Parsing local UTF-8 configs and applying redaction…")

        def worker():
            try:
                result = compare_files(Path(old), Path(new), old_format, new_format,
                                       paths_only=paths_only, cancelled=self.stop.is_set)
                self.queue.put(("done", result))
            except ConfigError as error:
                self.queue.put(("error", str(error)))
            except Exception:
                self.queue.put(("error", "Comparison failed unexpectedly."))
        Thread(target=worker, daemon=True).start()
        self.window.after(80, self.poll)

    def cancel(self):
        if self.running:
            self.stop.set()
            self.cancel_button.configure(state="disabled")
            self.status.set("Stopping…")

    def poll(self):
        try:
            event, result = self.queue.get_nowait()
        except Empty:
            self.window.after(80, self.poll)
            return
        self.running = False
        self.progress.stop()
        for widget in self.inputs:
            widget.configure(state="readonly" if isinstance(widget, ttk.Combobox) else "normal")
        self.start_button.configure(state="normal")
        self.paths_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")
        if event == "error":
            self.status.set(result)
            self.detail.set(result)
            return
        self.report = result
        self.added.set(str(result.added))
        self.removed.set(str(result.removed))
        self.changed.set(str(result.changed))
        self.redacted.set(str(result.redacted))
        self.render_rows()
        self.export_button.configure(state="normal")
        partial = "Partial results · " if result.cancelled else "Display limited · " if result.truncated else ""
        self.status.set(f"{partial}{result.old_format.upper()} → {result.new_format.upper()} · Review redacted reports before sharing.")
        self.detail.set("Select a change to inspect its sanitized, redacted preview. Ctrl+C copies the report row.")

    def render_rows(self):
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        self.rows.clear()
        if self.report is None:
            return
        query = self.filter.get().strip().casefold()
        kind = self.kind.get().lower()
        for change in self.report.changes:
            if query not in change.path.casefold():
                continue
            if kind == "redacted" and not change.redacted:
                continue
            if kind not in {"all changes", "redacted"} and change.kind != kind:
                continue
            row = self.table.insert("", "end", values=(change.kind.capitalize(), change.path or "<root>",
                change.before if change.before is not None else "—", change.after if change.after is not None else "—"),
                tags=("redacted" if change.redacted else change.kind,))
            self.rows[row] = change
            if len(self.rows) >= 3000:
                break

    def inspect(self, _event=None):
        selection = self.table.selection()
        if not selection or selection[0] not in self.rows:
            return
        item = self.rows[selection[0]]
        self.detail.set(f"{item.path or '<root>'}  ·  {item.kind}\n"
                        f"Before ({item.before_type}): {item.before if item.before is not None else '—'}\n"
                        f"After ({item.after_type}): {item.after if item.after is not None else '—'}")

    def copy_change(self, _event=None):
        selection = self.table.selection()
        if selection and selection[0] in self.rows:
            from dataclasses import asdict
            self.window.clipboard_clear()
            self.window.clipboard_append(json.dumps(asdict(self.rows[selection[0]]), ensure_ascii=False, indent=2))

    def export(self):
        if self.report is None:
            return
        filename = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json", filetypes=[("Redacted JSON", "*.json")])
        if filename:
            try:
                # No existing file overwritten by an export.
                with Path(filename).open("x", encoding="utf-8") as output:
                    json.dump(self.report.as_dict(), output, ensure_ascii=False, indent=2)
                self.status.set("Redacted metadata report exported.")
            except OSError:
                messagebox.showerror("ConfigDiff", "Could not create a new report file; choose a different filename.", parent=self.window)

    def close(self):
        self.stop.set()
        self.window.destroy()


def run(old=None, new=None):
    root = tk.Tk()
    ConfigDiffWindow(root, old, new)
    root.mainloop()
