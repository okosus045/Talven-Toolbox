"""Desktop QR workspace with explicit public payload entry and local image export."""
from __future__ import annotations

from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import make_qr, validate_url, contact_payload, write_new, dark_runs, QR

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#161d28", "#253241", "#101823", "#edf3fa", "#abbaca", "#8bd9fd", "#3b4e65"
FONT = "Segoe UI"


class QRComposerWindow:
    def __init__(self, window):
        self.window = window
        self.window.title("QRComposer")
        self.window.geometry("1040x700")
        self.window.minsize(760, 550)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.result: QR | None = None
        self.running = False
        self.revision = 0
        self.level = tk.StringVar(value="M")
        self.quiet = tk.StringVar(value="4")
        self.scale = tk.StringVar(value="8")
        self.url = tk.StringVar()
        self.contact = {name: tk.StringVar() for name in ("name", "phone", "email", "organization", "website")}
        self.status = tk.StringVar(value="Enter public information, then generate a local QR code.")
        self.meta = tk.StringVar(value="No QR generated")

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
        style.map("Primary.TButton", background=[("active", "#b2e8ff"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("TNotebook", background=PANEL, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(12, 8))
        style.map("TNotebook.Tab", foreground=[("selected", TEXT)], background=[("selected", LINE)])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="QRComposer", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="LOCAL PUBLIC QR  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Compose a readable public QR code. Nothing is opened or sent.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        content = ttk.Panedwindow(main, orient="horizontal")
        content.pack(fill="both", expand=True)
        left = ttk.Frame(content, style="Card.TFrame", padding=(14, 12))
        right = ttk.Frame(content, style="Card.TFrame", padding=(14, 12))
        content.add(left, weight=1)
        content.add(right, weight=1)
        ttk.Label(left, text="Payload", style="Card.TLabel", font=(FONT, 16, "bold")).pack(anchor="w")
        ttk.Label(left, text="QR codes are not encrypted. Enter public data only.",
                  style="CardMuted.TLabel", wraplength=420).pack(anchor="w", pady=(3, 10))
        self.tabs = ttk.Notebook(left)
        self.tabs.pack(fill="both", expand=True)
        text_page = ttk.Frame(self.tabs, padding=8, style="Card.TFrame")
        url_page = ttk.Frame(self.tabs, padding=8, style="Card.TFrame")
        contact_page = ttk.Frame(self.tabs, padding=8, style="Card.TFrame")
        self.tabs.add(text_page, text="Text")
        self.tabs.add(url_page, text="URL")
        self.tabs.add(contact_page, text="Contact")
        self.text = tk.Text(text_page, width=40, height=8, font=(FONT, 12), wrap="word",
                            borderwidth=0, highlightthickness=0, background=FIELD,
                            foreground=TEXT, insertbackground=TEXT, padx=8, pady=8)
        self.text.pack(fill="both", expand=True)
        self.text.bind("<<Modified>>", self.text_changed)
        self.text.edit_modified(False)
        ttk.Label(url_page, text="Public HTTP/HTTPS URL", style="CardMuted.TLabel").pack(anchor="w", pady=(0, 5))
        ttk.Entry(url_page, textvariable=self.url).pack(fill="x")
        ttk.Label(url_page, text="The app never opens the URL. Credential-bearing links are rejected.",
                  style="CardMuted.TLabel", wraplength=370).pack(anchor="w", pady=8)
        for key, label in [("name", "Display name *"), ("organization", "Organization"), ("phone", "Public phone"),
                           ("email", "Public email"), ("website", "Public website")]:
            row = ttk.Frame(contact_page, style="Card.TFrame")
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, style="CardMuted.TLabel", width=16, anchor="w").pack(side="left")
            ttk.Entry(row, textvariable=self.contact[key]).pack(side="left", fill="x", expand=True)

        settings = ttk.Frame(left, style="Card.TFrame")
        settings.pack(fill="x", pady=(12, 8))
        settings.columnconfigure(1, weight=1)
        ttk.Label(settings, text="Error correction", style="CardMuted.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Combobox(settings, textvariable=self.level, state="readonly", values=["L","M","Q","H"], width=6).grid(row=0, column=1, sticky="w")
        ttk.Label(settings, text="Quiet zone (modules)", style="CardMuted.TLabel").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(settings, textvariable=self.quiet, width=8).grid(row=1, column=1, sticky="w")
        ttk.Label(settings, text="Pixels per module", style="CardMuted.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(settings, textvariable=self.scale, width=8).grid(row=2, column=1, sticky="w")
        row = ttk.Frame(left, style="Card.TFrame")
        row.pack(fill="x")
        self.generate_button = ttk.Button(row, text="Generate QR", style="Primary.TButton", command=self.generate)
        self.generate_button.pack(side="left")
        self.progress = ttk.Progressbar(row, mode="indeterminate", length=90)
        self.progress.pack(side="right")

        ttk.Label(right, text="Local preview", style="Card.TLabel", font=(FONT, 16, "bold")).pack(anchor="w")
        self.canvas = tk.Canvas(right, background=FIELD, highlightthickness=0, borderwidth=0, width=380, height=380)
        self.canvas.pack(fill="both", expand=True, pady=12)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        ttk.Label(right, textvariable=self.meta, style="CardMuted.TLabel", wraplength=420).pack(anchor="w")
        exports = ttk.Frame(right, style="Card.TFrame")
        exports.pack(fill="x", pady=(10, 0))
        self.png_button = ttk.Button(exports, text="Save PNG…", command=lambda: self.export(".png"), state="disabled")
        self.png_button.pack(side="left")
        self.svg_button = ttk.Button(exports, text="Save SVG…", command=lambda: self.export(".svg"), state="disabled")
        self.svg_button.pack(side="left", padx=8)
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(8, 0))

        for variable in (self.url, self.level, self.quiet, self.scale, *self.contact.values()):
            variable.trace_add("write", lambda *_: self.invalidate())
        self.tabs.bind("<<NotebookTabChanged>>", lambda _: self.invalidate())
        window.bind("<Control-Return>", lambda _: self.generate())
        self.draw()

    def text_changed(self, _event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.invalidate()

    def invalidate(self):
        self.revision += 1
        self.result = None
        self.meta.set("No current QR generated")
        self.png_button.configure(state="disabled")
        self.svg_button.configure(state="disabled")
        self.draw()
        self.status.set("Input or settings changed. Generate a new QR.")

    def payload(self):
        index = self.tabs.index(self.tabs.select())
        if index == 0:
            return self.text.get("1.0", "end-1c")
        if index == 1:
            return validate_url(self.url.get().strip())
        return contact_payload(**{key: var.get() for key, var in self.contact.items()})

    def generate(self):
        if self.running:
            return
        try:
            payload = self.payload()
            quiet, scale = int(self.quiet.get()), int(self.scale.get())
        except (ValueError, UnicodeError) as error:
            self.status.set(str(error))
            return
        level = self.level.get()
        revision = self.revision
        self.running = True
        self.generate_button.configure(state="disabled")
        self.png_button.configure(state="disabled")
        self.svg_button.configure(state="disabled")
        self.progress.start(14)
        self.status.set("Generating locally…")

        def worker():
            try:
                self.queue.put(("done", revision, make_qr(payload, level, quiet, scale)))
            except ValueError as error:
                self.queue.put(("error", revision, str(error)))
            except Exception:
                self.queue.put(("error", revision, "Local QR encoder unavailable."))
        Thread(target=worker, daemon=True).start()
        self.window.after(80, self.poll)

    def poll(self):
        try:
            event, revision, value = self.queue.get_nowait()
        except Empty:
            self.window.after(80, self.poll)
            return
        self.running = False
        self.progress.stop()
        self.generate_button.configure(state="normal")
        if revision != self.revision:
            self.status.set("Input changed during generation; generate again.")
            return
        if event == "error":
            self.result = None
            self.meta.set("No QR generated")
            self.status.set(value)
            self.draw()
            return
        self.result = value
        self.meta.set(f"Version {value.version} · {value.modules} × {value.modules} symbol modules · ECC {value.error_correction}\n"
                      f"Quiet zone: {value.quiet_zone} modules · Image: {value.size_px} × {value.size_px} px · {value.backend}")
        self.png_button.configure(state="normal")
        self.svg_button.configure(state="normal")
        self.draw()
        self.status.set("QR generated locally. Save an image only if you intend to share its public payload.")

    def draw(self):
        self.canvas.delete("all")
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.result is None:
            self.canvas.create_text(max(50, width/2), max(50, height/2), text="Generate a public QR code",
                                    fill=MUTED, font=(FONT, 12), justify="center")
            return
        qr = self.result
        unit = max(1, min((width-20)//qr.full_modules, (height-20)//qr.full_modules))
        side = unit*qr.full_modules
        left, top = (width-side)//2, (height-side)//2
        self.canvas.create_rectangle(left, top, left+side, top+side, fill="white", outline="")
        start_x, start_y = left+qr.quiet_zone*unit, top+qr.quiet_zone*unit
        for y, row in enumerate(qr.symbols):
            for x, count in dark_runs(row):
                self.canvas.create_rectangle(start_x+x*unit, start_y+y*unit,
                                             start_x+(x+count)*unit, start_y+(y+1)*unit, fill="black", outline="")

    def export(self, extension):
        if self.result is None:
            return
        chosen = filedialog.asksaveasfilename(parent=self.window, defaultextension=extension,
                                            filetypes=[("QR image", "*"+extension)])
        if chosen:
            try:
                path = Path(chosen)
                if path.suffix.casefold() != extension:
                    raise ValueError("Choose the selected image extension.")
                write_new(self.result, path)
                self.status.set("New QR image saved. No existing file overwritten.")
            except (OSError, ValueError) as error:
                messagebox.showerror("QRComposer", str(error), parent=self.window)


def run():
    window = tk.Tk()
    QRComposerWindow(window)
    window.mainloop()
