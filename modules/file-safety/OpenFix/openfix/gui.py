"""Desktop diagnosis interface; all inspection is done locally in a worker."""
from __future__ import annotations

from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import diagnose, copy_corrected, Diagnosis

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#101925", "#1a2838", "#0f1723", "#f0f5fa", "#9eb2c8", "#65d6be", "#2f4158"
WARN = "#ffca81"
FONT = "Segoe UI"


class OpenFixWindow:
    def __init__(self, window, initial=None):
        self.window = window
        self.window.title("OpenFix")
        self.window.geometry("900x650")
        self.window.minsize(630, 510)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.result: Diagnosis | None = None
        self.running = False
        self.file = tk.StringVar(value=str(initial or ""))
        self.status = tk.StringVar(value="Choose a file to diagnose.")
        self.format = tk.StringVar(value="—")
        self.file_info = tk.StringVar(value="No file selected")
        self.health = tk.StringVar(value="READY")

        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT,
                        fieldbackground=FIELD, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("Muted.TLabel", foreground=MUTED, background=BG)
        style.configure("Card.TLabel", foreground=TEXT, background=PANEL)
        style.configure("CardMuted.TLabel", foreground=MUTED, background=PANEL)
        style.configure("Health.TLabel", foreground=ACCENT, background=PANEL, font=(FONT, 10, "bold"))
        style.configure("TEntry", padding=8, foreground=TEXT, insertcolor=TEXT)
        style.configure("TButton", padding=(12, 9), background=LINE, foreground=TEXT, borderwidth=0)
        style.map("TButton", background=[("active", "#42546a"), ("disabled", PANEL)],
                  foreground=[("disabled", "#748396")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#10232b", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#95e6d5"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="OpenFix", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="FILE INSPECTOR  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Find the real format and possible reasons a file cannot open.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(2, 15))

        row = ttk.Frame(main, style="Card.TFrame", padding=(12, 12))
        row.pack(fill="x")
        self.field = ttk.Entry(row, textvariable=self.file)
        self.field.pack(side="left", fill="x", expand=True)
        self.browse_button = ttk.Button(row, text="Browse…", command=self.browse)
        self.browse_button.pack(side="left", padx=8)
        self.analyze_button = ttk.Button(row, text="Inspect", style="Primary.TButton", command=self.inspect)
        self.analyze_button.pack(side="left")
        cards = ttk.Frame(main, style="Card.TFrame", padding=(16, 11))
        cards.pack(fill="x", pady=(12, 8))
        info = ttk.Frame(cards, style="Card.TFrame")
        info.pack(side="left", fill="x", expand=True)
        ttk.Label(info, text="DETECTED FORMAT", style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
        ttk.Label(info, textvariable=self.format, style="Card.TLabel", font=(FONT, 20, "bold")).pack(anchor="w")
        ttk.Label(info, textvariable=self.file_info, style="CardMuted.TLabel", wraplength=560).pack(anchor="w", pady=(2, 0))
        ttk.Label(cards, textvariable=self.health, style="Health.TLabel").pack(side="right", anchor="n")

        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=(4, 8))
        ttk.Label(actions, text="Diagnosis", font=(FONT, 13, "bold")).pack(side="left")
        self.progress = ttk.Progressbar(actions, mode="indeterminate", length=90)
        self.progress.pack(side="right")
        self.copy_button = ttk.Button(actions, text="Save corrected copy…", state="disabled", command=self.save_copy)
        self.copy_button.pack(side="right", padx=8)

        body = ttk.Frame(main, style="Card.TFrame")
        body.pack(fill="both", expand=True)
        self.output = tk.Text(body, width=45, height=8, wrap="word", borderwidth=0, highlightthickness=0, background=FIELD,
                              foreground=TEXT, insertbackground=TEXT, padx=14, pady=12,
                              font=(FONT, 11), spacing3=4)
        self.output.tag_configure("heading", foreground=ACCENT, font=(FONT, 11, "bold"), spacing1=10)
        self.output.tag_configure("warning", foreground=WARN)
        self.output.tag_configure("muted", foreground=MUTED)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.output.yview)
        scroll.pack(side="right", fill="y")
        self.output.configure(yscrollcommand=scroll.set)
        self.output.pack(fill="both", expand=True)
        self.write([("muted", "Select an image, document, archive, or text file. Nothing is launched or altered.")])
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=800).pack(anchor="w", pady=(8, 0))
        window.bind("<Return>", lambda _: self.inspect())
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.file.trace_add("write", self.invalidate)
        if initial:
            window.after(50, self.inspect)

    def close(self):
        if self.running:
            messagebox.showinfo("OpenFix", "Wait for the current operation to finish.", parent=self.window)
        else:
            self.window.destroy()

    def invalidate(self, *_):
        if not self.running:
            self.result = None
            self.copy_button.configure(state="disabled")

    def browse(self):
        chosen = filedialog.askopenfilename(parent=self.window)
        if chosen:
            self.file.set(chosen)
            self.inspect()

    def write(self, rows):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        for tag, text in rows:
            self.output.insert("end", text + "\n", tag)
        self.output.configure(state="disabled")

    def set_running(self, running):
        self.running = running
        for widget in (self.field, self.browse_button, self.analyze_button):
            widget.configure(state="disabled" if running else "normal")
        self.copy_button.configure(state="disabled")
        if running:
            self.progress.start(14)
        else:
            self.progress.stop()

    def worker(self, action):
        self.set_running(True)
        def run_action():
            try:
                self.queue.put(("done", action()))
            except Exception as error:
                self.queue.put(("error", error))
        Thread(target=run_action, daemon=True).start()
        self.window.after(80, self.poll)

    def inspect(self):
        if self.running:
            return
        chosen = self.file.get().strip()
        if not chosen:
            messagebox.showwarning("OpenFix", "Choose a regular file first.", parent=self.window)
            return
        self.health.set("INSPECTING")
        self.status.set("Checking signature and bounded structure…")
        self.write([("muted", "Inspecting local bytes…")])
        self.worker(lambda: diagnose(Path(chosen)))

    def poll(self):
        try:
            status, value = self.queue.get_nowait()
        except Empty:
            self.window.after(80, self.poll)
            return
        self.set_running(False)
        if status == "error":
            self.result = None
            self.health.set("ERROR")
            self.format.set("—")
            self.file_info.set("Unable to read or create file")
            self.status.set(str(value))
            self.write([("warning", str(value))])
            return
        self.result = value
        self.format.set(value.format)
        self.health.set(value.status.upper())
        self.file_info.set(f"{value.size:,} bytes  ·  {value.extension or 'No extension'}" +
                           ("  ·  Extension mismatch" if value.extension_mismatch else ""))
        lines = []
        if value.issues:
            lines.append(("heading", "Problems found"))
            lines.extend(("warning", "• " + item) for item in value.issues)
        lines.append(("heading", "Evidence"))
        lines.extend(("", "• " + item) for item in value.facts)
        if value.application:
            lines.append(("heading", "Suggested application"))
            lines.append(("", value.application))
        if value.suggestions:
            lines.append(("heading", "What you can do"))
            lines.extend(("", "• " + item) for item in value.suggestions)
        lines.append(("muted", "This is not a full decoder, repair utility, or antivirus verdict."))
        self.write(lines)
        self.status.set("Inspection finished.")
        if value.copy_allowed:
            self.copy_button.configure(state="normal")

    def save_copy(self):
        result = self.result
        if result is None or not result.copy_allowed or self.running:
            return
        filename = filedialog.asksaveasfilename(parent=self.window,
            initialfile=Path(result.path).stem + "-corrected" + result.expected[0],
            defaultextension=result.expected[0], filetypes=[(result.format, "*" + result.expected[0])])
        if not filename:
            return
        self.health.set("COPYING")
        self.status.set("Writing an explicitly selected new copy and verifying SHA-256…")
        def copy_action():
            return copy_corrected(Path(result.path), Path(filename))
        self.worker(copy_action)


def run(initial=None):
    root = tk.Tk()
    OpenFixWindow(root, initial)
    root.mainloop()
