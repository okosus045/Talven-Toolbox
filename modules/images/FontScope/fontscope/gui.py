"""Desktop font inspection without font installation, rendering or external services."""
from __future__ import annotations

import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import scan, cp_label, Report

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#161724", "#23253a", "#10121e", "#f0effa", "#a9acc9", "#c5a6ff", "#393e57"
WARN = "#ffd08a"
FONT = "Segoe UI"


class FontScopeWindow:
    def __init__(self, window, initial=None, sample="Hello Мир"):
        self.window = window
        self.window.title("FontScope")
        self.window.geometry("1120x770")
        self.window.minsize(760, 600)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.stop = Event()
        self.report: Report | None = None
        self.running = False
        self.paths = [Path(p) for p in (initial or [])]
        self.rows = {}
        self.source_summary = tk.StringVar(value="No local fonts selected")
        self.status = tk.StringVar(value="Choose fonts and enter the text whose characters you need.")
        self.font_count = tk.StringVar(value="—")
        self.scalar_count = tk.StringVar(value="—")
        self.duplicate_count = tk.StringVar(value="—")
        self.filter = tk.StringVar(value="")
        self.optional = tk.BooleanVar(value=False)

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
        style.map("TButton", background=[("active", "#535977"), ("disabled", PANEL)],
                  foreground=[("disabled", "#8084a0")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#211833", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#ddc9ff"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                        bordercolor=LINE, rowheight=31, font=(FONT, 10))
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, padding=(8, 8),
                        font=(FONT, 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#4d3e67")])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="FontScope", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="LOCAL FONT EVIDENCE  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Find fonts that include the characters your project needs.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        controls = ttk.Frame(main, style="Card.TFrame", padding=(12, 10))
        controls.pack(fill="x")
        row = ttk.Frame(controls, style="Card.TFrame")
        row.pack(fill="x")
        self.add_files = ttk.Button(row, text="Add fonts…", command=self.choose_files)
        self.add_files.pack(side="left")
        self.add_folder = ttk.Button(row, text="Add folder…", command=self.choose_folder)
        self.add_folder.pack(side="left", padx=8)
        self.clear_button = ttk.Button(row, text="Clear", command=self.clear)
        self.clear_button.pack(side="left")
        ttk.Label(row, textvariable=self.source_summary, style="CardMuted.TLabel", wraplength=500).pack(side="left", padx=10)
        ttk.Label(controls, text="SAMPLE TEXT", style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w", pady=(9, 4))
        self.sample = tk.Text(controls, height=2, font=(FONT, 12), wrap="word", borderwidth=0, highlightthickness=0,
                              background=FIELD, foreground=TEXT, insertbackground=TEXT, padx=8, pady=6)
        self.sample.insert("1.0", sample)
        self.sample.pack(fill="x")

        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=10)
        self.start_button = ttk.Button(actions, text="Inspect fonts", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(actions, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=8)
        self.opt_button = ttk.Checkbutton(actions, text="Optional fontTools axes", variable=self.optional)
        self.opt_button.pack(side="left", padx=8)
        self.progress = ttk.Progressbar(actions, mode="indeterminate", length=90)
        self.progress.pack(side="right")
        self.export_button = ttk.Button(actions, text="Export JSON", command=self.export, state="disabled")
        self.export_button.pack(side="right", padx=8)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=(0, 10))
        for col, (title, var) in enumerate([("FONT FILES", self.font_count), ("SAMPLE CHARACTERS", self.scalar_count),
                                            ("EXACT DUPLICATE GROUPS", self.duplicate_count)]):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(13, 7))
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            cards.columnconfigure(col, weight=1)
            ttk.Label(card, text=title, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Card.TLabel", font=(FONT, 17, "bold")).pack(anchor="w")

        tools = ttk.Frame(main)
        tools.pack(fill="x", pady=(0, 5))
        ttk.Label(tools, text="Font faces", font=(FONT, 14, "bold")).pack(side="left")
        ttk.Entry(tools, width=23, textvariable=self.filter).pack(side="right")
        ttk.Label(tools, text="Filter", style="Muted.TLabel").pack(side="right", padx=6)

        panes = ttk.Panedwindow(main, orient="vertical")
        panes.pack(fill="both", expand=True)
        table_frame = ttk.Frame(panes)
        panes.add(table_frame, weight=3)
        self.table = ttk.Treeview(table_frame, show="headings", columns=("family", "style", "coverage", "duplicate", "filename"),
                                  selectmode="browse")
        for key, title, width in [("family", "Family", 195), ("style", "Style", 125), ("coverage", "Mapped scalars", 130),
                                  ("duplicate", "Exact duplicates", 130), ("filename", "File", 260)]:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=85, stretch=(key == "filename"))
        sy = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        sx = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.tag_configure("complete", foreground=ACCENT)
        self.table.tag_configure("unknown", foreground=WARN)
        self.table.bind("<<TreeviewSelect>>", self.inspect)
        self.table.bind("<Control-c>", self.copy_path)

        detail_frame = ttk.Frame(panes, style="Card.TFrame")
        panes.add(detail_frame, weight=2)
        self.detail = tk.Text(detail_frame, height=7, background=FIELD, foreground=TEXT, font=(FONT, 10),
                              borderwidth=0, highlightthickness=0, wrap="word", padx=12, pady=10, spacing3=3)
        self.detail.tag_configure("heading", foreground=ACCENT, font=(FONT, 11, "bold"), spacing1=5)
        self.detail.tag_configure("warn", foreground=WARN)
        self.detail.tag_configure("muted", foreground=MUTED)
        scrollbar = ttk.Scrollbar(detail_frame, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self.write([("muted", "Select a face to see its local metadata and missing/unknown Unicode characters.")])
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(6, 0))
        self.filter.trace_add("write", lambda *_: self.render_rows())
        window.bind("<Escape>", lambda _: self.cancel())
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.update_source()

    def update_source(self):
        names = ", ".join(path.name for path in self.paths[:3])
        self.source_summary.set(f"{len(self.paths)} selected · {names}" + (" …" if len(self.paths) > 3 else "") if self.paths else "No local fonts selected")

    def choose_files(self):
        chosen = filedialog.askopenfilenames(parent=self.window,
                  filetypes=[("Font files", "*.ttf *.otf *.ttc *.otc *.woff *.woff2")])
        self.paths.extend(Path(s) for s in chosen if Path(s) not in self.paths)
        self.update_source()

    def choose_folder(self):
        chosen = filedialog.askdirectory(parent=self.window)
        if chosen and Path(chosen) not in self.paths:
            self.paths.append(Path(chosen))
        self.update_source()

    def clear(self):
        self.paths.clear()
        self.update_source()

    def write(self, rows):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        for tag, text in rows:
            self.detail.insert("end", text + "\n", tag)
        self.detail.configure(state="disabled")

    def start(self):
        if self.running:
            return
        if not self.paths:
            messagebox.showwarning("FontScope", "Select a font file or directory.", parent=self.window)
            return
        sample = self.sample.get("1.0", "end-1c")
        use_fonttools = self.optional.get()
        paths = list(self.paths)
        self.report = None
        self.render_rows()
        self.write([("muted", "Hashing local font files and inspecting metadata…")])
        self.running = True
        self.stop.clear()
        for widget in (self.start_button, self.add_files, self.add_folder, self.clear_button, self.opt_button, self.export_button):
            widget.configure(state="disabled")
        self.sample.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.start(14)
        self.status.set("Inspecting fonts without installing them…")

        def worker():
            try:
                result = scan(paths, sample, use_fonttools=use_fonttools, cancelled=self.stop.is_set,
                              progress=lambda value: self.queue.put(("progress", value)))
                self.queue.put(("done", result))
            except Exception as error:
                self.queue.put(("error", error))
        Thread(target=worker, daemon=True).start()
        self.window.after(80, self.poll)

    def cancel(self):
        if self.running:
            self.stop.set()
            self.cancel_button.configure(state="disabled")
            self.status.set("Stopping…")

    def poll(self):
        while True:
            try:
                event, value = self.queue.get_nowait()
            except Empty:
                break
            if event == "progress":
                self.status.set(f"Inspected {value:,} entries…")
                continue
            self.running = False
            self.progress.stop()
            for widget in (self.start_button, self.add_files, self.add_folder, self.clear_button, self.opt_button):
                widget.configure(state="normal")
            self.sample.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            if event == "error":
                self.status.set(str(value))
                self.write([("warn", str(value))])
            else:
                self.report = value
                self.font_count.set(str(len(value.files)))
                self.scalar_count.set(str(len(value.requested)))
                self.duplicate_count.set(str(len(value.duplicates)))
                self.render_rows()
                self.export_button.configure(state="normal")
                partial = "Partial results · " if value.truncated or value.cancelled else ""
                self.status.set(f"{partial}{value.visited:,} entries · {value.skipped:,} skipped · No fonts installed.")
                self.write([("muted", note) for note in value.notes])
            return
        if self.running:
            self.window.after(80, self.poll)

    def render_rows(self):
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        self.rows.clear()
        if self.report is None:
            return
        duplicate_map = {path: len(group) for group in self.report.duplicates for path in group}
        requested = len(self.report.requested)
        query = self.filter.get().strip().casefold()
        for file in self.report.files:
            for face in file.faces or [None]:
                family = face.family if face else "Unknown"
                style = face.style if face else "Unknown"
                if query and query not in (file.path + " " + family + " " + style).casefold():
                    continue
                count = f"{len(face.covered)} / {requested}" if face else "Unknown"
                if face and face.unknown:
                    count += " + ?"
                tag = "unknown" if not face or face.unknown else "complete" if not face.missing else ""
                row = self.table.insert("", "end", values=(family, style, count, duplicate_map.get(file.path, "—"), Path(file.path).name),
                                        tags=(tag,))
                self.rows[row] = (file, face)
                if len(self.rows) >= 3000:
                    return

    def inspect(self, _event=None):
        selection = self.table.selection()
        if not selection or selection[0] not in self.rows:
            return
        file, face = self.rows[selection[0]]
        lines = [("heading", file.path), ("", f"{file.format} · {file.size:,} bytes"),
                 ("muted", "SHA-256: " + (file.sha256 or "Unknown"))]
        if face:
            lines += [("heading", f"Face {face.index}: {face.family} / {face.style}"),
                      ("", f"Full name: {face.full_name or 'Unknown'} · Version: {face.version or 'Unknown'}"),
                      ("", f"PostScript: {face.postscript_name or 'Unknown'} · Glyph count: {face.glyph_count if face.glyph_count is not None else 'Unknown'}")]
            if face.missing:
                lines += [("heading", "Not mapped in supported Unicode cmaps"),
                          ("", ", ".join(cp_label(cp) for cp in face.missing))]
            if face.unknown:
                lines += [("heading", "Unknown coverage"), ("warn", ", ".join(cp_label(cp) for cp in face.unknown))]
            if face.axes:
                lines.append(("heading", "Variation axes"))
                lines.extend(("", f"{axis['tag']}: {axis['minimum']} .. {axis['maximum']} · Default {axis['default']}") for axis in face.axes)
            lines.extend(("warn", note) for note in face.notes)
        lines.extend(("warn", note) for note in file.notes)
        if self.report:
            for group in self.report.duplicates:
                if file.path in group:
                    lines.append(("heading", "Exact-byte duplicates"))
                    lines.extend(("", path) for path in group)
            if self.report.excluded:
                lines.append(("muted", f"{len(self.report.excluded)} control/format/variation characters excluded."))
        self.write(lines)

    def copy_path(self, _event=None):
        selection = self.table.selection()
        if selection and selection[0] in self.rows:
            self.window.clipboard_clear()
            self.window.clipboard_append(self.rows[selection[0]][0].path)

    def export(self):
        if self.report is None:
            return
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json", filetypes=[("JSON report", "*.json")])
        if path:
            try:
                Path(path).write_text(json.dumps(self.report.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
                self.status.set("Metadata report exported. No font files exported.")
            except OSError as error:
                messagebox.showerror("FontScope", str(error), parent=self.window)

    def close(self):
        self.stop.set()
        self.window.destroy()


def run(paths=None, sample="Hello Мир"):
    root = tk.Tk()
    FontScopeWindow(root, paths, sample)
    root.mainloop()
