"""Desktop selected-file process-use inspection; no stop/unlock controls."""
from __future__ import annotations

import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import inspect, Report, format_report

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#151d29", "#233141", "#111923", "#eef4fa", "#a9bacb", "#9bd5f7", "#3b4e60"
WARN = "#ffd08a"
FONT = "Segoe UI"


class FileLockInspectorWindow:
    def __init__(self, window, initial=None):
        self.window = window
        self.window.title("FileLockInspector")
        self.window.geometry("1040x690")
        self.window.minsize(720, 535)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.stop = Event()
        self.report: Report | None = None
        self.running = False
        self.rows = {}
        self.path = tk.StringVar(value=str(initial or ""))
        self.backend = tk.StringVar(value="—")
        self.matches = tk.StringVar(value="—")
        self.visibility = tk.StringVar(value="—")
        self.status = tk.StringVar(value="Choose a local file whose process-use evidence you want to inspect.")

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
        style.map("TButton", background=[("active", "#4d6380"), ("disabled", PANEL)],
                  foreground=[("disabled", "#748396")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#10232b", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#c2eaff"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                        bordercolor=LINE, rowheight=31, font=(FONT, 10))
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, padding=(8, 8),
                        font=(FONT, 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#385469")])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="FileLockInspector", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="SELECTED-FILE EVIDENCE  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Find processes associated with one selected file. Nothing is forcibly closed.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        controls = ttk.Frame(main, style="Card.TFrame", padding=(12, 10))
        controls.pack(fill="x")
        self.entry = ttk.Entry(controls, textvariable=self.path)
        self.entry.pack(side="left", fill="x", expand=True)
        self.browse_button = ttk.Button(controls, text="Browse…", command=self.browse)
        self.browse_button.pack(side="left", padx=8)
        self.start_button = ttk.Button(controls, text="Inspect file", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(controls, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=(8, 0))

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=12)
        for col, (title, var) in enumerate([("BACKEND", self.backend), ("EVIDENCE ROWS", self.matches), ("VISIBILITY", self.visibility)]):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(12, 8))
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            cards.columnconfigure(col, weight=1)
            ttk.Label(card, text=title, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Card.TLabel", font=(FONT, 16, "bold"), wraplength=310).pack(anchor="w")

        tools = ttk.Frame(main)
        tools.pack(fill="x", pady=(0, 8))
        ttk.Label(tools, text="Observed use / locks", font=(FONT, 14, "bold")).pack(side="left")
        self.progress = ttk.Progressbar(tools, mode="indeterminate", length=90)
        self.progress.pack(side="right")
        self.copy_button = ttk.Button(tools, text="Copy report", command=self.copy_report, state="disabled")
        self.copy_button.pack(side="right", padx=8)

        panes = ttk.Panedwindow(main, orient="vertical")
        panes.pack(fill="both", expand=True)
        table_frame = ttk.Frame(panes)
        panes.add(table_frame, weight=3)
        self.table = ttk.Treeview(table_frame, show="headings", columns=("pid", "name", "evidence", "fds"), selectmode="browse")
        for key, title, width in [("pid", "PID", 90), ("name", "Process / label", 220), ("evidence", "Evidence", 370), ("fds", "FD matches", 110)]:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=75, stretch=(key == "evidence"))
        sy = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        sx = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.bind("<<TreeviewSelect>>", self.inspect_row)
        self.table.bind("<Control-c>", self.copy_row)
        self.table.tag_configure("kernel", foreground=WARN)

        detail_frame = ttk.Frame(panes, style="Card.TFrame")
        panes.add(detail_frame, weight=2)
        self.detail = tk.Text(detail_frame, height=6, background=FIELD, foreground=TEXT, font=(FONT, 10),
                              borderwidth=0, highlightthickness=0, wrap="word", padx=12, pady=10, spacing3=3)
        self.detail.tag_configure("heading", foreground=ACCENT, font=(FONT, 11, "bold"), spacing1=5)
        self.detail.tag_configure("warn", foreground=WARN)
        scrollbar = ttk.Scrollbar(detail_frame, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self.write([("", "Process-use evidence is not proof of an exclusive lock. Select a row to inspect details.")])
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(8, 0))
        window.bind("<Escape>", lambda _: self.cancel())
        window.protocol("WM_DELETE_WINDOW", self.close)

    def write(self, rows):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        for tag, text in rows:
            self.detail.insert("end", text + "\n", tag)
        self.detail.configure(state="disabled")

    def browse(self):
        chosen = filedialog.askopenfilename(parent=self.window)
        if chosen:
            self.path.set(chosen)

    def start(self):
        if self.running:
            return
        path = self.path.get().strip()
        if not path:
            messagebox.showwarning("FileLockInspector", "Choose a regular file.", parent=self.window)
            return
        self.running = True
        self.stop.clear()
        self.report = None
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        self.rows.clear()
        self.backend.set("—")
        self.matches.set("—")
        self.visibility.set("Inspecting")
        for widget in (self.entry, self.browse_button, self.start_button, self.copy_button):
            widget.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.start(14)
        self.status.set("Inspecting metadata for the selected file…")
        self.write([("", "Waiting for local OS evidence…")])

        def worker():
            try:
                result = inspect(Path(path), cancelled=self.stop.is_set,
                                 progress=lambda count: self.queue.put(("progress", count)))
                self.queue.put(("done", result))
            except Exception as error:
                self.queue.put(("error", error))
        Thread(target=worker, daemon=True).start()
        self.window.after(80, self.poll)

    def cancel(self):
        if self.running:
            self.stop.set()
            self.cancel_button.configure(state="disabled")
            self.status.set("Stopping after the current OS query returns…")

    def poll(self):
        while True:
            try:
                event, value = self.queue.get_nowait()
            except Empty:
                break
            if event == "progress":
                self.status.set(f"Inspected {value:,} descriptors…")
                continue
            self.running = False
            self.progress.stop()
            self.cancel_button.configure(state="disabled")
            for widget in (self.entry, self.browse_button, self.start_button):
                widget.configure(state="normal")
            if event == "error":
                self.visibility.set("Error")
                self.status.set(str(value))
                self.write([("warn", str(value))])
            else:
                self.report = value
                self.backend.set(value.backend)
                self.matches.set(str(len(value.matches)))
                self.visibility.set("Available scope" if value.complete else "Incomplete")
                for evidence in value.matches:
                    row = self.table.insert("", "end", values=(evidence.pid if evidence.pid is not None else "Unknown", evidence.name,
                        "; ".join(evidence.evidence), evidence.matching_fds if evidence.matching_fds is not None else "—"),
                        tags=("kernel",) if any("Kernel lock" in text for text in evidence.evidence) else ())
                    self.rows[row] = evidence
                rows = [("warn", "No matching evidence observed; file may still be locked.") ] if not value.matches else []
                rows.extend(("", note) for note in value.notes)
                rows.append(("warn", "If you recognize an application, save work and close it normally yourself. No processes or files are modified."))
                self.write(rows)
                self.copy_button.configure(state="normal")
                self.status.set("Inspection finished." if value.complete else "Inspection visibility is incomplete; read notes.")
            return
        if self.running:
            self.window.after(80, self.poll)

    def inspect_row(self, _event=None):
        selected = self.table.selection()
        if not selected or selected[0] not in self.rows:
            return
        evidence = self.rows[selected[0]]
        self.write([("heading", f"PID {evidence.pid if evidence.pid is not None else 'Unknown'} · {evidence.name}"),
                    ("", f"Name source: {evidence.name_source}")] +
                    [("", item) for item in evidence.evidence] +
                    [("warn", "This evidence may change. It does not authorize or recommend terminating a process.")])

    def copy_row(self, _event=None):
        selected = self.table.selection()
        if selected and selected[0] in self.rows:
            from dataclasses import asdict
            self.window.clipboard_clear()
            self.window.clipboard_append(json.dumps(asdict(self.rows[selected[0]]), ensure_ascii=False, indent=2))

    def copy_report(self):
        if self.report:
            self.window.clipboard_clear()
            self.window.clipboard_append(format_report(self.report))
            self.status.set("Inspection report copied. Review local file path before sharing.")

    def close(self):
        # Do not terminate an in-flight Restart Manager call. Wait so the
        # ephemeral inspection session can be ended normally.
        if self.running:
            self.cancel()
            messagebox.showinfo("FileLockInspector", "Wait for the current OS query to return.", parent=self.window)
        else:
            self.window.destroy()


def run(initial=None):
    root = tk.Tk()
    FileLockInspectorWindow(root, initial)
    root.mainloop()
