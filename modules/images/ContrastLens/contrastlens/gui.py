"""Native desktop contrast workspace and interactive color-pair matrix."""
from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser, ttk, messagebox

from .core import THRESHOLDS, parse_hex, assess, suggest, palette_matrix, parse_palette, ratio, Color

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#141a25", "#222d3c", "#101823", "#eff4fb", "#a9bacc", "#83d1ed", "#394a61"
PASS, FAIL = "#8ee4b5", "#ffb0ac"
FONT = "Segoe UI"


class ContrastLensWindow:
    def __init__(self, window):
        self.window = window
        self.window.title("ContrastLens")
        self.window.geometry("1040x750")
        self.window.minsize(760, 660)
        self.window.configure(bg=BG)
        self.foreground = tk.StringVar(value="#777777")
        self.background = tk.StringVar(value="#FFFFFF")
        self.target_choice = tk.StringVar(value="AA normal")
        self.adjustable = tk.StringVar(value="foreground")
        self.sample = tk.StringVar(value="Make your interface readable")
        self.ratio_text = tk.StringVar(value="—")
        self.status = tk.StringVar(value="Checking opaque sRGB colors.")
        self.assessment = None
        self.options = None
        self.debounce = None
        self.palette = []
        self.palette_target = tk.StringVar(value="AA normal")
        self.cards = {}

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
        style.map("Primary.TButton", background=[("active", "#b1e6f8"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 8))
        style.map("TNotebook.Tab", foreground=[("selected", TEXT)], background=[("selected", LINE)])

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="ContrastLens", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="WCAG TEXT CONTRAST  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Measure, preview and adjust foreground/background color pairs.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        self.tabs = ttk.Notebook(main)
        self.tabs.pack(fill="both", expand=True)
        self.check_page = ttk.Frame(self.tabs, padding=12)
        palette_page = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(self.check_page, text="Color pair")
        self.tabs.add(palette_page, text="Palette matrix")
        self.build_pair(self.check_page)
        self.build_palette(palette_page)
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(8, 0))
        for variable in (self.foreground, self.background, self.target_choice, self.adjustable, self.sample):
            variable.trace_add("write", self.schedule)
        self.refresh()

    def build_pair(self, parent):
        controls = ttk.Frame(parent, style="Card.TFrame", padding=(12, 10))
        controls.pack(fill="x")
        self.swatches = []
        for i, (name, variable) in enumerate([("FOREGROUND", self.foreground), ("BACKGROUND", self.background)]):
            group = ttk.Frame(controls, style="Card.TFrame")
            group.grid(row=0, column=i, sticky="ew", padx=(0, 8))
            controls.columnconfigure(i, weight=1)
            ttk.Label(group, text=name, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w", pady=(0, 4))
            row = ttk.Frame(group, style="Card.TFrame")
            row.pack(fill="x")
            swatch = tk.Canvas(row, width=34, height=34, background=LINE, borderwidth=0, highlightthickness=0)
            swatch.pack(side="left", padx=(0, 6))
            swatch.bind("<Button-1>", lambda _, v=variable: self.choose(v))
            self.swatches.append(swatch)
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
            ttk.Button(row, text="Pick…", command=lambda v=variable: self.choose(v)).pack(side="left", padx=(6, 0))
        ttk.Button(controls, text="Swap", command=self.swap).grid(row=0, column=2, sticky="s", pady=1)

        preview = tk.Frame(parent, bg="#FFFFFF", padx=20, pady=14)
        preview.pack(fill="x", pady=10)
        self.preview = preview
        self.preview_heading = tk.Label(preview, text="Make your interface readable", font=(FONT, 24, "bold"),
                                        fg="#777777", bg="#FFFFFF", anchor="w", justify="left")
        self.preview_heading.pack(fill="x")
        self.preview_body = tk.Label(preview, text="Example body text · 12 pt", font=(FONT, 12),
                                     fg="#777777", bg="#FFFFFF", anchor="w")
        self.preview_body.pack(fill="x", pady=(4, 0))
        preview.bind("<Configure>", lambda e: self.preview_heading.configure(wraplength=max(200, e.width - 45)))

        sample_row = ttk.Frame(parent)
        sample_row.pack(fill="x")
        ttk.Label(sample_row, text="Preview text", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        ttk.Entry(sample_row, textvariable=self.sample).pack(side="left", fill="x", expand=True)
        ttk.Button(sample_row, text="Copy ratio", command=self.copy_ratio).pack(side="right", padx=(8, 0))

        results = ttk.Frame(parent)
        results.pack(fill="x", pady=(10, 0))
        ratio_card = ttk.Frame(results, style="Card.TFrame", padding=(14, 7))
        ratio_card.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 6))
        ttk.Label(ratio_card, text="CONTRAST", style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
        ttk.Label(ratio_card, textvariable=self.ratio_text, style="Card.TLabel", font=(FONT, 26, "bold")).pack(anchor="w")
        results.columnconfigure(0, weight=1)
        for i, name in enumerate(THRESHOLDS):
            card = tk.Frame(results, bg=PANEL, padx=10, pady=6)
            column = 1 + i % 2
            row = i // 2
            card.grid(row=row, column=column, sticky="nsew", padx=3, pady=2)
            results.columnconfigure(column, weight=1)
            tk.Label(card, text=f"{name} · {THRESHOLDS[name]:g}:1", fg=MUTED, bg=PANEL,
                     font=(FONT, 9, "bold"), anchor="w").pack(fill="x")
            label = tk.Label(card, text="—", bg=PANEL, fg=TEXT, font=(FONT, 12, "bold"), anchor="w")
            label.pack(fill="x")
            self.cards[name] = label

        alternative_header = ttk.Frame(parent)
        alternative_header.pack(fill="x", pady=(12, 5))
        ttk.Label(alternative_header, text="Suggested colors", font=(FONT, 14, "bold")).pack(side="left")
        ttk.Combobox(alternative_header, state="readonly", textvariable=self.adjustable,
                     values=["foreground", "background"], width=13).pack(side="right")
        ttk.Label(alternative_header, text="Adjust", style="Muted.TLabel").pack(side="right", padx=6)
        ttk.Combobox(alternative_header, state="readonly", textvariable=self.target_choice,
                     values=list(THRESHOLDS), width=12).pack(side="right", padx=(0, 8))
        self.alternatives = ttk.Frame(parent, style="Card.TFrame", padding=(10, 6))
        self.alternatives.pack(fill="x")
        self.alternatives.columnconfigure(0, weight=1)
        ttk.Label(parent, text="Large text: at least 18 pt regular or 14 pt bold. Pass/fail uses unrounded ratios.",
                  style="Muted.TLabel").pack(anchor="w", pady=(7, 0))

    def build_palette(self, parent):
        upper = ttk.Frame(parent, style="Card.TFrame", padding=(12, 10))
        upper.pack(fill="x")
        ttk.Label(upper, text="PALETTE HEX COLORS", style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
        self.palette_input = tk.Text(upper, height=3, font=(FONT, 11), wrap="word",
                                     borderwidth=0, highlightthickness=0, background=FIELD,
                                     foreground=TEXT, insertbackground=TEXT, padx=8, pady=6)
        self.palette_input.insert("1.0", "#FFFFFF  #161F2E  #777777  #83D1ED  #BA4A48")
        self.palette_input.pack(fill="x", pady=5)
        row = ttk.Frame(upper, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="Compare palette", style="Primary.TButton", command=self.draw_palette).pack(side="left")
        ttk.Combobox(row, state="readonly", textvariable=self.palette_target,
                     values=list(THRESHOLDS), width=12).pack(side="left", padx=8)
        ttk.Label(row, text="Rows = text colors · Columns = backgrounds · Click any pair", style="CardMuted.TLabel").pack(side="right")
        matrix_frame = ttk.Frame(parent)
        matrix_frame.pack(fill="both", expand=True, pady=9)
        self.canvas = tk.Canvas(matrix_frame, background=FIELD, highlightthickness=0, borderwidth=0)
        sy = ttk.Scrollbar(matrix_frame, orient="vertical", command=self.canvas.yview)
        sx = ttk.Scrollbar(matrix_frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        matrix_frame.rowconfigure(0, weight=1)
        matrix_frame.columnconfigure(0, weight=1)
        self.canvas.bind("<Button-1>", self.matrix_click)
        self.palette_target.trace_add("write", lambda *_: self.draw_palette())
        self.draw_palette()

    def schedule(self, *_):
        if self.debounce is not None:
            self.window.after_cancel(self.debounce)
        self.debounce = self.window.after(120, self.refresh)

    def choose(self, variable):
        try:
            initial = parse_hex(variable.get()).hex
        except ValueError:
            initial = "#FFFFFF"
        _, color = colorchooser.askcolor(initialcolor=initial, parent=self.window)
        if color:
            variable.set(color.upper())

    def swap(self):
        fg, bg = self.foreground.get(), self.background.get()
        self.foreground.set(bg)
        self.background.set(fg)

    def refresh(self):
        self.debounce = None
        try:
            fg, bg = parse_hex(self.foreground.get()), parse_hex(self.background.get())
            current = assess(fg, bg)
            options = suggest(fg, bg, THRESHOLDS[self.target_choice.get()], self.adjustable.get())
        except ValueError as error:
            self.status.set(str(error))
            self.ratio_text.set("—")
            self.assessment = None
            self.options = None
            for label in self.cards.values():
                label.configure(text="—", fg=TEXT)
            for child in self.alternatives.winfo_children():
                child.destroy()
            return
        self.assessment, self.options = current, options
        self.swatches[0].configure(background=fg.hex)
        self.swatches[1].configure(background=bg.hex)
        self.preview.configure(bg=bg.hex)
        self.preview_heading.configure(fg=fg.hex, bg=bg.hex, text=self.sample.get()[:70] or "Sample text")
        self.preview_body.configure(fg=fg.hex, bg=bg.hex)
        self.ratio_text.set(f"{current.ratio:.3f}:1")
        for name, result in current.passes.items():
            self.cards[name].configure(text="PASS" if result else "FAIL", fg=PASS if result else FAIL)
        for child in self.alternatives.winfo_children():
            child.destroy()
        if not options.attainable:
            ttk.Label(self.alternatives, text=f"Target cannot be reached with the other color fixed. Best endpoint: {options.best_possible_color} ({options.best_possible_ratio:.3f}:1).",
                      style="CardMuted.TLabel", wraplength=850).pack(anchor="w")
        else:
            for alternative in options.alternatives:
                row = ttk.Frame(self.alternatives, style="Card.TFrame")
                row.pack(fill="x", pady=2)
                swatch = tk.Canvas(row, width=28, height=28, background=alternative.color, borderwidth=0, highlightthickness=0)
                swatch.pack(side="left", padx=(0, 7))
                title = f"{alternative.color} · {alternative.direction} · {alternative.ratio:.3f}:1 · " + ("hue approx. retained" if alternative.hue_preserved else "hue changes")
                ttk.Label(row, text=title, style="Card.TLabel").pack(side="left")
                ttk.Button(row, text="Apply", command=lambda value=alternative.color: self.apply(value)).pack(side="right")
        self.status.set("Opaque sRGB contrast only. This does not certify full WCAG conformance.")

    def apply(self, color):
        var = self.foreground if self.adjustable.get() == "foreground" else self.background
        var.set(color)

    def copy_ratio(self):
        if self.assessment:
            self.window.clipboard_clear()
            self.window.clipboard_append(f"{self.assessment.foreground} on {self.assessment.background}: {self.assessment.ratio:.6f}:1")

    def draw_palette(self):
        try:
            colors = parse_palette(self.palette_input.get("1.0", "end-1c"))
            matrix = palette_matrix(colors, THRESHOLDS[self.palette_target.get()])
        except ValueError as error:
            self.status.set(str(error))
            return
        self.palette = colors
        self.canvas.delete("all")
        left, top, width, height = 114, 44, 104, 67
        self.canvas.create_text(8, 22, text="FG ↘ BG", fill=MUTED, anchor="w", font=(FONT, 10, "bold"))
        def header_text(color):
            black, white = Color(0, 0, 0), Color(255, 255, 255)
            return "#000000" if ratio(color, black) >= ratio(color, white) else "#FFFFFF"
        for index, color in enumerate(colors):
            x = left + index * width
            y = top + index * height
            self.canvas.create_rectangle(x, 0, x+width-2, top-3, fill=color.hex, outline=LINE)
            self.canvas.create_text(x+width/2, 20, text=color.hex, fill=header_text(color), font=(FONT, 10, "bold"))
            self.canvas.create_rectangle(0, y, left-3, y+height-2, fill=color.hex, outline=LINE)
            self.canvas.create_text(left/2, y+height/2, text=color.hex, fill=header_text(color), font=(FONT, 10, "bold"))
        for r, fg in enumerate(colors):
            for c, bg in enumerate(colors):
                x, y = left+c*width, top+r*height
                cell = matrix["matrix"][r][c]
                self.canvas.create_rectangle(x, y, x+width-2, y+height-2, fill=PANEL, outline=LINE)
                self.canvas.create_rectangle(x+1, y+1, x+width-3, y+height-24, fill=bg.hex, outline="")
                self.canvas.create_text(x+width/2, y+19, text="Aa", fill=fg.hex, font=(FONT, 18, "bold"))
                msg = f"{cell['ratio']:.2f} {'PASS' if cell['passes'] else 'FAIL'}"
                self.canvas.create_text(x+width/2, y+height-12, text=msg, fill=PASS if cell["passes"] else FAIL,
                                        font=(FONT, 9, "bold"))
        self.canvas.configure(scrollregion=(0, 0, left+width*len(colors), top+height*len(colors)))
        self.status.set(f"Palette matrix · {len(colors)} colors · target {matrix['target']:g}:1. Click a pair to inspect it.")

    def matrix_click(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        if x < 114 or y < 44:
            return
        col, row = int((x-114)//104), int((y-44)//67)
        if 0 <= row < len(self.palette) and 0 <= col < len(self.palette):
            self.foreground.set(self.palette[row].hex)
            self.background.set(self.palette[col].hex)
            self.target_choice.set(self.palette_target.get())
            self.tabs.select(self.check_page)


def run():
    root = tk.Tk()
    ContrastLensWindow(root)
    root.mainloop()
