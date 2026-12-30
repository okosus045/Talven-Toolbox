"""Desktop Markdown outline with local plain-text source navigation."""
from __future__ import annotations

from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import load, write_toc, format_report, Outline, MAX_FILES

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#161d28", "#253342", "#111923", "#eef4f9", "#a9bacb", "#94d5f7", "#3b4e60"
WARN = "#ffd08a"
FONT = "Segoe UI"


class MarkdownOutlineWindow:
    def __init__(self, window, initial=None):
        self.window = window
        self.window.title("MarkdownOutline")
        self.window.geometry("1160x760")
        self.window.minsize(760, 550)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.stop = Event()
        self.paths = [Path(p) for p in (initial or [])]
        self.documents: list[Outline] = []
        self.current: Outline | None = None
        self.running = False
        self.rows = {}
        self.source_summary = tk.StringVar(value="No Markdown files selected")
        self.status = tk.StringVar(value="Select local Markdown files. Nothing is rendered as HTML or opened externally.")
        self.heading_count = tk.StringVar(value="—")
        self.word_count = tk.StringVar(value="—")
        self.gap_count = tk.StringVar(value="—")
        self.duplicate_count = tk.StringVar(value="—")
        self.source_title = tk.StringVar(value="Selected source")
        self.issue_text = tk.StringVar(value="Choose a document and heading to navigate.")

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
        ttk.Label(header, text="MarkdownOutline", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="LOCAL DOCUMENT MAP  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Navigate headings, find outline gaps, and prepare a standalone contents fragment.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        controls = ttk.Frame(main, style="Card.TFrame", padding=(12, 10))
        controls.pack(fill="x")
        self.choose_button = ttk.Button(controls, text="Add Markdown files…", command=self.choose)
        self.choose_button.pack(side="left")
        self.clear_button = ttk.Button(controls, text="Clear", command=self.clear)
        self.clear_button.pack(side="left", padx=8)
        ttk.Label(controls, textvariable=self.source_summary, style="CardMuted.TLabel", wraplength=500).pack(side="left", padx=5)
        self.start_button = ttk.Button(controls, text="Analyze", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="right")
        self.cancel_button = ttk.Button(controls, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="right", padx=8)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=12)
        for col, (title, var) in enumerate([("HEADINGS", self.heading_count), ("WORDS", self.word_count),
                                            ("LEVEL GAPS", self.gap_count), ("DUPLICATE BASES", self.duplicate_count)]):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(12, 8))
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            cards.columnconfigure(col, weight=1)
            ttk.Label(card, text=title, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Card.TLabel", font=(FONT, 19, "bold")).pack(anchor="w")

        tools = ttk.Frame(main)
        tools.pack(fill="x", pady=(0, 8))
        ttk.Label(tools, text="Document", style="Muted.TLabel").pack(side="left")
        self.selector = ttk.Combobox(tools, state="readonly", values=[], width=35)
        self.selector.pack(side="left", padx=8)
        self.selector.bind("<<ComboboxSelected>>", self.select_document)
        self.progress = ttk.Progressbar(tools, mode="indeterminate", length=90)
        self.progress.pack(side="right")
        self.toc_button = ttk.Button(tools, text="Save TOC…", command=self.export_toc, state="disabled")
        self.toc_button.pack(side="right", padx=8)
        self.summary_button = ttk.Button(tools, text="Copy summary", command=self.copy_summary, state="disabled")
        self.summary_button.pack(side="right")

        panes = ttk.Panedwindow(main, orient="horizontal")
        panes.pack(fill="both", expand=True)
        outline_panel = ttk.Frame(panes, style="Card.TFrame", padding=(8, 8))
        source_panel = ttk.Frame(panes, style="Card.TFrame", padding=(8, 8))
        panes.add(outline_panel, weight=1)
        panes.add(source_panel, weight=1)

        ttk.Label(outline_panel, text="Heading hierarchy", style="Card.TLabel", font=(FONT, 13, "bold")).pack(anchor="w", pady=(0, 5))
        table_frame = ttk.Frame(outline_panel)
        table_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table_frame, show="tree headings", columns=("level", "line", "words"), selectmode="browse", height=6)
        self.tree.heading("#0", text="Title")
        self.tree.column("#0", width=220, minwidth=130, stretch=True)
        for key, title, width in [("level", "Level", 58), ("line", "Line", 65), ("words", "Section", 80)]:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=45, stretch=False)
        sy = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        sx = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.tree.tag_configure("warn", foreground=WARN)
        self.tree.bind("<<TreeviewSelect>>", self.navigate)
        ttk.Label(outline_panel, textvariable=self.issue_text, style="CardMuted.TLabel", wraplength=400).pack(anchor="w", pady=(8, 0))

        ttk.Label(source_panel, textvariable=self.source_title, style="Card.TLabel", font=(FONT, 13, "bold")).pack(anchor="w", pady=(0, 5))
        source_frame = ttk.Frame(source_panel)
        source_frame.pack(fill="both", expand=True)
        self.source = tk.Text(source_frame, width=48, height=12, background=FIELD, foreground=TEXT, font=("Consolas", 11), wrap="none",
                              borderwidth=0, highlightthickness=0, padx=8, pady=8, state="disabled")
        self.source.tag_configure("selected_heading", background="#304e63", foreground=ACCENT)
        source_y = ttk.Scrollbar(source_frame, orient="vertical", command=self.source.yview)
        source_x = ttk.Scrollbar(source_frame, orient="horizontal", command=self.source.xview)
        self.source.configure(yscrollcommand=source_y.set, xscrollcommand=source_x.set)
        self.source.grid(row=0, column=0, sticky="nsew")
        source_y.grid(row=0, column=1, sticky="ns")
        source_x.grid(row=1, column=0, sticky="ew")
        source_frame.rowconfigure(0, weight=1)
        source_frame.columnconfigure(0, weight=1)
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=970).pack(anchor="w", pady=(8, 0))
        window.bind("<Escape>", lambda _: self.cancel())
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.update_source()

    def update_source(self):
        names = ", ".join(path.name for path in self.paths[:3])
        self.source_summary.set(f"{len(self.paths)} selected · {names}" + (" …" if len(self.paths) > 3 else "") if self.paths else "No Markdown files selected")

    def choose(self):
        files = filedialog.askopenfilenames(parent=self.window, filetypes=[("Markdown", "*.md *.markdown *.mdown *.mkd")])
        new = [Path(path) for path in files if Path(path) not in self.paths]
        if len(self.paths)+len(new) > MAX_FILES:
            messagebox.showwarning("MarkdownOutline", f"Select at most {MAX_FILES} files.", parent=self.window)
            return
        self.paths.extend(new)
        self.update_source()

    def clear(self):
        self.paths.clear()
        self.documents.clear()
        self.current = None
        self.selector.configure(values=[])
        self.selector.set("")
        self.render()
        self.update_source()

    def start(self):
        if self.running:
            return
        if not 1 <= len(self.paths) <= MAX_FILES:
            messagebox.showwarning("MarkdownOutline", f"Choose 1–{MAX_FILES} Markdown files.", parent=self.window)
            return
        paths = list(self.paths)
        self.documents = []
        self.current = None
        self.render()
        self.running = True
        self.stop.clear()
        for widget in (self.start_button, self.choose_button, self.clear_button, self.summary_button, self.toc_button):
            widget.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.start(14)
        self.status.set("Parsing selected local Markdown files…")

        def worker():
            results = []
            failures = 0
            for index, path in enumerate(paths):
                if self.stop.is_set():
                    break
                self.queue.put(("progress", (index+1,len(paths))))
                try:
                    results.append(load(path, cancelled=self.stop.is_set))
                except Exception:
                    failures += 1
            self.queue.put(("done", (results, failures)))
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
                self.status.set(f"Analyzing file {value[0]} of {value[1]}…")
                continue
            self.running = False
            self.progress.stop()
            self.cancel_button.configure(state="disabled")
            for widget in (self.start_button, self.choose_button, self.clear_button):
                widget.configure(state="normal")
            self.documents, failures = value
            self.selector.configure(values=[f"{i+1}. {Path(doc.file).name}" for i,doc in enumerate(self.documents)])
            if self.documents:
                self.selector.current(0)
                self.current = self.documents[0]
                self.render()
            self.status.set(f"{'Cancelled · ' if self.stop.is_set() else ''}{len(self.documents)} document(s) · {failures} unreadable/unsupported · Originals unchanged.")
            return
        if self.running:
            self.window.after(80, self.poll)

    def select_document(self, _event=None):
        index = self.selector.current()
        if 0 <= index < len(self.documents):
            self.current = self.documents[index]
            self.render()

    def render(self):
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        self.rows.clear()
        self.source.configure(state="normal")
        self.source.delete("1.0", "end")
        if self.current is None:
            self.source.configure(state="disabled")
            self.source_title.set("Selected source")
            for variable in (self.heading_count, self.word_count, self.gap_count, self.duplicate_count):
                variable.set("—")
            self.summary_button.configure(state="disabled")
            self.toc_button.configure(state="disabled")
            self.issue_text.set("Choose a document and heading to navigate.")
            return
        doc = self.current
        self.source.insert("1.0", doc.text)
        self.source.configure(state="disabled")
        self.source_title.set(Path(doc.file).name)
        self.heading_count.set(str(len(doc.headings)))
        self.word_count.set(str(doc.word_count))
        self.gap_count.set(str(sum(issue.category=="HEADING_GAP" for issue in doc.issues)))
        self.duplicate_count.set(str(doc.duplicate_groups))
        issue_lines = {issue.line for issue in doc.issues}
        item_ids = {}
        for heading in doc.headings:
            parent = item_ids.get(heading.parent, "")
            item = self.tree.insert(parent, "end", text=heading.title or "(empty heading)",
                                    values=(f"H{heading.level}", heading.line, heading.direct_words),
                                    tags=("warn",) if heading.line in issue_lines else (), open=heading.depth < 2)
            item_ids[heading.index] = item
            self.rows[item] = heading
        self.summary_button.configure(state="normal")
        self.toc_button.configure(state="normal" if doc.headings and not doc.partial else "disabled")
        self.issue_text.set("Select a heading to jump to source. Summary excludes headings unless explicitly exported.")

    def navigate(self, _event=None):
        selection = self.tree.selection()
        if not selection or selection[0] not in self.rows or not self.current:
            return
        heading = self.rows[selection[0]]
        self.source.tag_remove("selected_heading", "1.0", "end")
        self.source.tag_add("selected_heading", f"{heading.line}.0", f"{heading.end_line}.end")
        self.source.see(f"{heading.line}.0")
        issues = [issue.detail for issue in self.current.issues if issue.line == heading.line]
        self.issue_text.set(f"Line {heading.line} · Approximate anchor #{heading.anchor}\n"
                            f"Direct prose: {heading.direct_words} words · Subtree: {heading.subtree_words} words"
                            + ("\n" + "\n".join(issues) if issues else ""))

    def copy_summary(self):
        if self.current:
            self.window.clipboard_clear()
            self.window.clipboard_append(format_report(self.current, include_headings=False))
            self.status.set("Summary copied without heading titles or anchors.")

    def export_toc(self):
        if self.current is None:
            return
        chosen = filedialog.asksaveasfilename(parent=self.window, defaultextension=".md", filetypes=[("Markdown TOC", "*.md")])
        if chosen:
            try:
                write_toc(self.current, Path(chosen))
                self.status.set("Standalone TOC saved; original unchanged. Review approximate anchors.")
            except (OSError, ValueError) as error:
                messagebox.showerror("MarkdownOutline", str(error), parent=self.window)

    def close(self):
        self.stop.set()
        self.window.destroy()


def run(paths=None):
    root = tk.Tk()
    MarkdownOutlineWindow(root, paths)
    root.mainloop()
