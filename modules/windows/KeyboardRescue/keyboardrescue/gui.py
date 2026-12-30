"""Desktop wrong-keyboard-layout recovery; no background keyboard or clipboard hooks."""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import preview, read_local, write_new, Preview, MAX_CHARS

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#141b26", "#253040", "#101823", "#eff3fa", "#abb9cc", "#8bd9fd", "#3b4e65"
FONT = "Segoe UI"


class KeyboardRescueWindow:
    def __init__(self, window):
        self.window = window
        self.window.title("KeyboardRescue")
        self.window.geometry("1080x735")
        self.window.minsize(720, 545)
        self.window.configure(bg=BG)
        self.result: Preview | None = None
        self.hint_mode = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Enter or explicitly paste text, then preview both directions.")
        self.hint = tk.StringVar(value="The two previews are deterministic keyboard mappings.")
        self.length = tk.StringVar(value="0 characters")

        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT, fieldbackground=FIELD,
                        bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("Muted.TLabel", foreground=MUTED, background=BG)
        style.configure("Card.TLabel", foreground=TEXT, background=PANEL)
        style.configure("CardMuted.TLabel", foreground=MUTED, background=PANEL)
        style.configure("TButton", padding=(12, 9), background=LINE, foreground=TEXT, borderwidth=0)
        style.map("TButton", background=[("active", "#4d6380"), ("disabled", PANEL)],
                  foreground=[("disabled", "#748396")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#10232b", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#b2e8ff"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="KeyboardRescue", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="EN ↔ RU LAYOUT  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Recover text typed with the wrong keyboard layout, locally.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        panes = ttk.Panedwindow(main, orient="vertical")
        panes.pack(fill="both", expand=True)
        source = ttk.Frame(panes, style="Card.TFrame", padding=(12, 10))
        panes.add(source, weight=2)
        top = ttk.Frame(source, style="Card.TFrame")
        top.pack(fill="x", pady=(0, 7))
        ttk.Label(top, text="INPUT", style="CardMuted.TLabel", font=(FONT, 10, "bold")).pack(side="left")
        ttk.Label(top, textvariable=self.length, style="CardMuted.TLabel").pack(side="left", padx=12)
        ttk.Button(top, text="Open UTF-8 file…", command=self.open_file).pack(side="right")
        ttk.Button(top, text="Paste", command=self.paste).pack(side="right", padx=6)
        ttk.Button(top, text="Clear", command=self.clear).pack(side="right")
        editor = ttk.Frame(source, style="Card.TFrame")
        editor.pack(fill="both", expand=True)
        self.input = tk.Text(editor, width=48, height=5, background=FIELD, foreground=TEXT, insertbackground=TEXT, font=(FONT, 12),
                             wrap="word", borderwidth=0, highlightthickness=0, padx=10, pady=8, undo=True)
        sy = ttk.Scrollbar(editor, orient="vertical", command=self.input.yview)
        self.input.configure(yscrollcommand=sy.set)
        sy.pack(side="right", fill="y")
        self.input.pack(fill="both", expand=True)
        self.input.bind("<<Modified>>", self.modified)

        actions = ttk.Frame(source, style="Card.TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Preview both", style="Primary.TButton", command=self.run_preview).pack(side="left")
        ttk.Label(actions, text="Ctrl+Enter", style="CardMuted.TLabel").pack(side="left", padx=8)
        ttk.Checkbutton(actions, text="Show uncertain language hint", variable=self.hint_mode,
                        command=self.invalidate).pack(side="right")

        previews = ttk.Frame(panes)
        panes.add(previews, weight=3)
        preview_header = ttk.Frame(previews)
        preview_header.pack(fill="x", pady=(8, 6))
        ttk.Label(preview_header, text="Conversion previews", font=(FONT, 14, "bold")).pack(side="left")
        ttk.Label(preview_header, text="Physical-key mapping · punctuation can change", style="Muted.TLabel").pack(side="right")
        columns = ttk.Panedwindow(previews, orient="horizontal")
        columns.pack(fill="both", expand=True)
        self.outputs = {}
        self.output_buttons = []
        for direction, title, caption in (("en-ru", "EN → RU", "QWERTY keys as ЙЦУКЕН"),
                                           ("ru-en", "RU → EN", "ЙЦУКЕН keys as QWERTY")):
            panel = ttk.Frame(columns, style="Card.TFrame", padding=(10, 9))
            columns.add(panel, weight=1)
            ttk.Label(panel, text=title, style="Card.TLabel", font=(FONT, 17, "bold")).pack(anchor="w")
            ttk.Label(panel, text=caption, style="CardMuted.TLabel", font=(FONT, 10)).pack(anchor="w", pady=(0, 5))
            area = ttk.Frame(panel, style="Card.TFrame")
            area.pack(fill="both", expand=True)
            out = tk.Text(area, width=32, height=4, background=FIELD, foreground=TEXT, font=(FONT, 12), wrap="word",
                          borderwidth=0, highlightthickness=0, padx=10, pady=8, state="disabled")
            scroll = ttk.Scrollbar(area, orient="vertical", command=out.yview)
            out.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            out.pack(fill="both", expand=True)
            self.outputs[direction] = out
            buttons = ttk.Frame(panel, style="Card.TFrame")
            buttons.pack(fill="x", pady=(7, 0))
            copy_button = ttk.Button(buttons, text="Copy", command=lambda d=direction: self.copy(d), state="disabled")
            copy_button.pack(side="left")
            save_button = ttk.Button(buttons, text="Save UTF-8…", command=lambda d=direction: self.export(d), state="disabled")
            save_button.pack(side="right")
            self.output_buttons.extend((copy_button, save_button))

        ttk.Label(main, textvariable=self.hint, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(8, 2))
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w")
        window.bind("<Control-Return>", lambda _: self.run_preview())
        self.input.focus_set()
        self.input.edit_modified(False)

    def set_input(self, value):
        if len(value) > MAX_CHARS:
            messagebox.showwarning("KeyboardRescue", "Input exceeds the character limit.", parent=self.window)
            return
        self.input.delete("1.0", "end")
        self.input.insert("1.0", value)
        self.input.edit_modified(False)
        self.length.set(f"{len(value):,} characters")
        self.invalidate()

    def modified(self, _event=None):
        if self.input.edit_modified():
            self.input.edit_modified(False)
            # Tk count avoids making a copy of the input on every editing event.
            count = self.input.count("1.0", "end-1c", "chars")
            self.length.set(f"{count[0] if count else 0:,} characters")
            self.invalidate()

    def invalidate(self):
        if self.result is not None:
            self.result = None
            for widget in self.outputs.values():
                widget.configure(state="normal")
                widget.delete("1.0", "end")
                widget.configure(state="disabled")
            for button in self.output_buttons:
                button.configure(state="disabled")
        self.status.set("Input ready. Preview both directions.")
        self.hint.set("The two previews are deterministic keyboard mappings.")

    def paste(self):
        # Clipboard is accessed only in response to this explicit Paste action.
        try:
            value = self.window.clipboard_get()
        except tk.TclError:
            messagebox.showwarning("KeyboardRescue", "Clipboard does not contain text.", parent=self.window)
            return
        if not isinstance(value, str):
            return
        self.set_input(value)

    def clear(self):
        self.set_input("")

    def open_file(self):
        path = filedialog.askopenfilename(parent=self.window, filetypes=[("Text files", "*.txt *.md *.csv *.log"), ("All files", "*")])
        if path:
            try:
                self.set_input(read_local(Path(path)))
            except (OSError, ValueError) as error:
                messagebox.showerror("KeyboardRescue", str(error), parent=self.window)

    def run_preview(self):
        text = self.input.get("1.0", "end-1c")
        try:
            result = preview(text, self.hint_mode.get())
        except ValueError as error:
            self.status.set(str(error))
            return
        self.result = result
        for direction, value in (("en-ru", result.en_ru), ("ru-en", result.ru_en)):
            widget = self.outputs[direction]
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", value)
            widget.configure(state="disabled")
        for button in self.output_buttons:
            button.configure(state="normal")
        self.hint.set(result.hint.message if result.hint else
                      "Review both previews. Digits and unmapped characters are retained; mapped punctuation follows physical keys.")
        self.status.set("Preview ready. No clipboard or file was changed.")

    def output(self, direction):
        if self.result is None:
            return None
        return self.result.en_ru if direction == "en-ru" else self.result.ru_en

    def copy(self, direction):
        value = self.output(direction)
        if value is not None:
            self.window.clipboard_clear()
            self.window.clipboard_append(value)
            self.status.set("Selected conversion copied to clipboard.")

    def export(self, direction):
        value = self.output(direction)
        if value is None:
            return
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".txt",
                                          filetypes=[("UTF-8 text", "*.txt"), ("All files", "*")])
        if path:
            try:
                write_new(Path(path), value)
                self.status.set("Selected conversion saved as a new UTF-8 file.")
            except (OSError, ValueError) as error:
                messagebox.showerror("KeyboardRescue", str(error), parent=self.window)


def run():
    root = tk.Tk()
    KeyboardRescueWindow(root)
    root.mainloop()
