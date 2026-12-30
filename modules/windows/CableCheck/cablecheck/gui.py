"""Desktop USB inspection and snapshot comparison."""
from __future__ import annotations

from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import capture, compare, load_snapshot, speed_text, Snapshot, format_comparison
from .__main__ import save_snapshot

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#101923", "#1a2738", "#0f1723", "#eef4fa", "#9eb2c7", "#75bfff", "#2d4159"
WARN = "#ffd08a"
FONT = "Segoe UI"


class CableCheckWindow:
    def __init__(self, window):
        self.window = window
        self.window.title("CableCheck")
        self.window.geometry("1100x720")
        self.window.minsize(750, 560)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.current: Snapshot | None = None
        self.baseline: Snapshot | None = None
        self.rows = {}
        self.baseline_text = tk.StringVar(value="Not set")
        self.current_text = tk.StringVar(value="Not captured")
        self.speeds_text = tk.StringVar(value="—")
        self.status = tk.StringVar(value="Capture a USB inventory. Reconnect safely, then capture again to compare.")
        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT, fieldbackground=FIELD,
                        bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("Muted.TLabel", foreground=MUTED, background=BG)
        style.configure("Card.TLabel", foreground=TEXT, background=PANEL)
        style.configure("CardMuted.TLabel", foreground=MUTED, background=PANEL)
        style.configure("TButton", padding=(12, 9), background=LINE, foreground=TEXT, borderwidth=0)
        style.map("TButton", background=[("active", "#405875"), ("disabled", PANEL)],
                  foreground=[("disabled", "#748396")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#10232b", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#a0d4ff"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(12, 8))
        style.map("TNotebook.Tab", foreground=[("selected", TEXT)], background=[("selected", LINE)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                        bordercolor=LINE, rowheight=31, font=(FONT, 10))
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, padding=(8, 8),
                        font=(FONT, 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#2a4d6c")])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="CableCheck", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="USB CONNECTION EVIDENCE   /   0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Compare USB devices and negotiated data speed when the OS exposes it.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        cards = ttk.Frame(main)
        cards.pack(fill="x")
        for col, (title, var) in enumerate([("BASELINE", self.baseline_text), ("CURRENT CAPTURE", self.current_text),
                                             ("KNOWN DATA SPEEDS", self.speeds_text)]):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(13, 10))
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            cards.columnconfigure(col, weight=1)
            ttk.Label(card, text=title, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Card.TLabel", font=(FONT, 15, "bold"), wraplength=310).pack(anchor="w")

        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=12)
        self.capture_button = ttk.Button(actions, text="Capture current", style="Primary.TButton", command=self.start)
        self.capture_button.pack(side="left")
        self.base_button = ttk.Button(actions, text="Set baseline", command=self.set_baseline, state="disabled")
        self.base_button.pack(side="left", padx=8)
        self.load_button = ttk.Button(actions, text="Load baseline…", command=self.load_baseline)
        self.load_button.pack(side="left")
        self.compare_button = ttk.Button(actions, text="Compare", command=self.show_comparison, state="disabled")
        self.compare_button.pack(side="left", padx=8)
        self.progress = ttk.Progressbar(actions, mode="indeterminate", length=80)
        self.progress.pack(side="right")
        self.save_button = ttk.Button(actions, text="Save current…", command=self.export, state="disabled")
        self.save_button.pack(side="right", padx=8)

        self.tabs = ttk.Notebook(main)
        self.tabs.pack(fill="both", expand=True)
        device_page = ttk.Frame(self.tabs, padding=8)
        diff_page = ttk.Frame(self.tabs, padding=8)
        self.diff_page = diff_page
        self.tabs.add(device_page, text="Present devices")
        self.tabs.add(diff_page, text="Snapshot changes")
        table_frame = ttk.Frame(device_page)
        table_frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_frame, show="headings", columns=("name", "ids", "location", "speed", "power"), selectmode="browse")
        for key, title, width in [("name", "Device", 260), ("ids", "VID : PID", 100), ("location", "Port / location", 180),
                                  ("speed", "Negotiated speed", 145), ("power", "Descriptor max*", 120)]:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=80, anchor="w", stretch=(key == "name"))
        scroll_y = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        scroll_x = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.tag_configure("known", foreground=ACCENT)
        self.table.bind("<<TreeviewSelect>>", self.inspect)
        self.details = tk.Text(device_page, height=6, font=(FONT, 10), wrap="word", borderwidth=0,
                               highlightthickness=0, background=FIELD, foreground=TEXT, padx=10, pady=8)
        self.details.pack(fill="x", pady=(8, 0))
        self.diff = tk.Text(diff_page, font=(FONT, 11), wrap="word", borderwidth=0, highlightthickness=0,
                            background=FIELD, foreground=TEXT, padx=14, pady=12, spacing3=4)
        bar = ttk.Scrollbar(diff_page, orient="vertical", command=self.diff.yview)
        self.diff.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.diff.pack(fill="both", expand=True)
        self.write(self.details, "Select a device to see the evidence. *Descriptor max is NOT electrical current or power.")
        self.write(self.diff, "Set a baseline and capture a second snapshot to compare.")
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(8, 0))

    def write(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def start(self):
        self.capture_button.configure(state="disabled")
        self.compare_button.configure(state="disabled")
        self.base_button.configure(state="disabled")
        self.save_button.configure(state="disabled")
        self.progress.start(14)
        self.status.set("Reading USB metadata from the operating system…")
        def worker():
            try:
                self.queue.put(("done", capture()))
            except Exception as error:
                self.queue.put(("error", error))
        Thread(target=worker, daemon=True).start()
        self.window.after(80, self.poll)

    def poll(self):
        try:
            action, result = self.queue.get_nowait()
        except Empty:
            self.window.after(80, self.poll)
            return
        self.capture_button.configure(state="normal")
        self.progress.stop()
        if action == "error":
            self.status.set(str(result))
            return
        self.current = result
        self.current_text.set(f"{len(result.devices)} devices" + ("" if result.complete else " · incomplete"))
        self.speeds_text.set(f"{sum(d.negotiated_mbps is not None for d in result.devices)} / {len(result.devices)}")
        rows = self.table.get_children()
        if rows:
            self.table.delete(*rows)
        self.rows.clear()
        for d in result.devices:
            item = self.table.insert("", "end", values=(d.name, f"{d.vendor_id or '????'}:{d.product_id or '????'}",
                d.location, speed_text(d.negotiated_mbps), f"{d.descriptor_max_power_ma} mA" if d.descriptor_max_power_ma is not None else "Unknown"),
                tags=("known",) if d.negotiated_mbps is not None else ())
            self.rows[item] = d
        self.write(self.details, "\n".join(result.notes))
        self.base_button.configure(state="normal")
        self.save_button.configure(state="normal")
        if self.baseline:
            self.compare_button.configure(state="normal")
        self.status.set(f"Captured using {result.backend}. No transfer or charging test was performed.")

    def inspect(self, _event=None):
        selection = self.table.selection()
        if not selection or selection[0] not in self.rows:
            return
        d = self.rows[selection[0]]
        self.write(self.details,
            f"{d.name} · {d.category}\nLocation: {d.location}\n"
            f"Negotiated speed: {speed_text(d.negotiated_mbps)} ({d.speed_source})\n"
            f"USB descriptor revision: {d.usb_descriptor or 'Unknown'} (not a speed measurement)\n"
            f"Configuration maximum current: {str(d.descriptor_max_power_ma) + ' mA' if d.descriptor_max_power_ma is not None else 'Unknown'} (not actual current)\n"
            "Charging watts, cable quality and real throughput cannot be established from these metadata alone.")

    def set_baseline(self):
        if self.current is not None:
            self.baseline = self.current
            self.baseline_text.set(f"{len(self.baseline.devices)} devices")
            self.compare_button.configure(state="normal")
            self.status.set("Baseline set. Capture again after changing the connection, then compare.")

    def load_baseline(self):
        chosen = filedialog.askopenfilename(parent=self.window, filetypes=[("CableCheck snapshot", "*.json")])
        if chosen:
            try:
                self.baseline = load_snapshot(Path(chosen))
                self.baseline_text.set(f"{len(self.baseline.devices)} devices")
                if self.current is not None:
                    self.compare_button.configure(state="normal")
            except (OSError, ValueError, UnicodeError) as error:
                messagebox.showerror("CableCheck", str(error), parent=self.window)

    def show_comparison(self):
        if self.current is None or self.baseline is None:
            return
        try:
            result = compare(self.baseline, self.current)
            self.write(self.diff, format_comparison(result))
            self.tabs.select(self.diff_page)
            self.status.set(f"Comparison complete: {len(result.changes)} observed changes.")
        except ValueError as error:
            messagebox.showerror("CableCheck", str(error), parent=self.window)

    def export(self):
        if self.current is None:
            return
        chosen = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json",
                                          filetypes=[("CableCheck snapshot", "*.json")])
        if chosen:
            try:
                save_snapshot(self.current, Path(chosen))
                self.status.set("Snapshot saved without overwriting existing files.")
            except OSError as error:
                messagebox.showerror("CableCheck", str(error), parent=self.window)


def run():
    root = tk.Tk()
    CableCheckWindow(root)
    root.mainloop()
