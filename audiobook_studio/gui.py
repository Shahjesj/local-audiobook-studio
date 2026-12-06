"""Premium dark GUI for the Local AI Audiobook Studio (CustomTkinter).

Design: deep charcoal background, one warm amber accent, generous
spacing, clear hierarchy — a book-first layout: chapters on the left,
narration controls on the right, one big Generate button.
"""

from __future__ import annotations

import queue
import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from .audio import format_duration
from .book import load_book
from .engine import TTSEngine
from .project import AudiobookProject
from .voices import VOICES, get_voice

# -- design system ---------------------------------------------------------
BG = "#0E0F13"          # near-black
SURFACE = "#17191F"     # cards
SURFACE2 = "#1F222B"    # inputs / rows
BORDER = "#2A2E39"
TEXT = "#F2F0EA"         # warm off-white
MUTED = "#9A978E"        # muted warm grey
ACCENT = "#E0A83C"      # warm amber
ACCENT_HOVER = "#C98F2A"
ACCENT_TEXT = "#17130A"
GREEN = "#4ADE80"

FONT_TITLE = ("Segoe UI", 26, "bold")
FONT_SUB = ("Segoe UI", 13)
FONT_H = ("Segoe UI", 14, "bold")
FONT_BODY = ("Segoe UI", 13)
FONT_SMALL = ("Segoe UI", 12)
FONT_MONO = ("Consolas", 12)

VOICE_LABELS = [v.label for v in VOICES]
VOICE_IDS = [v.id for v in VOICES]


def _label_for(voice_id: str) -> str:
    try:
        return get_voice(voice_id).label
    except ValueError:
        return voice_id


class AudiobookApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("Local Audiobook Studio")
        self.geometry("1120x720")
        self.minsize(980, 640)
        self.configure(fg_color=BG)

        self.project: AudiobookProject | None = None
        self.output_dir = Path.cwd() / "output"
        self._msg_queue: queue.Queue = queue.Queue()
        self._generating = False
        self._chapter_voice_vars: dict[int, ctk.StringVar] = {}

        self._build()
        self.after(150, self._pump_queue)

    # -- layout ------------------------------------------------------------
    def _build(self):
        # Header -----------------------------------------------------------
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=28, pady=(22, 6))
        ctk.CTkLabel(header, text="Local Audiobook Studio",
                     font=FONT_TITLE, text_color=TEXT).pack(side="left")
        ctk.CTkLabel(header, text="  fully local · no cloud · no subscription",
                     font=FONT_SMALL, text_color=MUTED).pack(side="left", pady=(10, 0))

        ctk.CTkLabel(
            self,
            text="Turn any book into a narrated audiobook. Pick a book, pick a voice "
                 "for each chapter, press Generate.",
            font=FONT_SUB, text_color=MUTED,
        ).pack(anchor="w", padx=28, pady=(0, 14))

        # Main split -------------------------------------------------------
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=28, pady=(0, 10))
        main.grid_columnconfigure(0, weight=3)
        main.grid_columnconfigure(1, weight=2)
        main.grid_rowconfigure(0, weight=1)

        # Left: book + chapters -------------------------------------------
        left = ctk.CTkFrame(main, fg_color=SURFACE, corner_radius=16,
                            border_width=1, border_color=BORDER)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(left, text="Your book", font=FONT_H,
                     text_color=TEXT).pack(anchor="w", padx=20, pady=(16, 8))
        file_row = ctk.CTkFrame(left, fg_color="transparent")
        file_row.pack(fill="x", padx=20)
        self.file_entry = ctk.CTkEntry(
            file_row, placeholder_text="Choose a .txt, .md, .pdf or .epub book…",
            font=FONT_BODY, fg_color=SURFACE2, border_color=BORDER,
            text_color=TEXT, height=38)
        self.file_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(file_row, text="Browse", command=self._browse_book,
                      font=FONT_BODY, fg_color=SURFACE2, hover_color=BORDER,
                      text_color=TEXT, border_width=1, border_color=BORDER,
                      width=96, height=38).pack(side="left")

        self.book_info = ctk.CTkLabel(
            left, text="No book loaded yet — pick a book to see its chapters.",
            font=FONT_SMALL, text_color=MUTED, wraplength=520, justify="left")
        self.book_info.pack(anchor="w", padx=20, pady=(12, 4))

        ctk.CTkLabel(left, text="Chapters", font=FONT_H,
                     text_color=TEXT).pack(anchor="w", padx=20, pady=(10, 6))
        self.chapter_frame = ctk.CTkScrollableFrame(
            left, fg_color="transparent", height=300)
        self.chapter_frame.pack(fill="both", expand=True, padx=12, pady=(0, 16))
        self._chapter_placeholder()

        # Right: narration controls ----------------------------------------
        right = ctk.CTkFrame(main, fg_color=SURFACE, corner_radius=16,
                             border_width=1, border_color=BORDER)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(right, text="Narration", font=FONT_H,
                     text_color=TEXT).pack(anchor="w", padx=20, pady=(16, 10))

        ctk.CTkLabel(right, text="Narrator voice", font=FONT_SMALL,
                     text_color=MUTED).pack(anchor="w", padx=20)
        self.narrator_var = ctk.StringVar(value=VOICE_LABELS[0])
        ctk.CTkOptionMenu(right, variable=self.narrator_var, values=VOICE_LABELS,
                          font=FONT_BODY, fg_color=SURFACE2,
                          button_color=ACCENT, button_hover_color=ACCENT_HOVER,
                          text_color=TEXT, height=38).pack(fill="x", padx=20, pady=(4, 12))

        ctk.CTkLabel(right, text="Speed", font=FONT_SMALL,
                     text_color=MUTED).pack(anchor="w", padx=20)
        speed_row = ctk.CTkFrame(right, fg_color="transparent")
        speed_row.pack(fill="x", padx=20, pady=(2, 4))
        self.speed_var = ctk.DoubleVar(value=1.0)
        self.speed_label = ctk.CTkLabel(speed_row, text="1.00×", font=FONT_BODY,
                                        text_color=TEXT, width=52)
        self.speed_label.pack(side="right")
        ctk.CTkSlider(speed_row, variable=self.speed_var, from_=0.5, to=2.0,
                      number_of_steps=15, progress_color=ACCENT,
                      button_color=ACCENT, button_hover_color=ACCENT_HOVER,
                      command=self._on_speed).pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(right, text="Pause between chapters", font=FONT_SMALL,
                     text_color=MUTED).pack(anchor="w", padx=20, pady=(6, 0))
        pause_row = ctk.CTkFrame(right, fg_color="transparent")
        pause_row.pack(fill="x", padx=20, pady=(2, 4))
        self.pause_var = ctk.DoubleVar(value=1.0)
        self.pause_label = ctk.CTkLabel(pause_row, text="1.0 s", font=FONT_BODY,
                                        text_color=TEXT, width=52)
        self.pause_label.pack(side="right")
        ctk.CTkSlider(pause_row, variable=self.pause_var, from_=0.0, to=5.0,
                      number_of_steps=10, progress_color=ACCENT,
                      button_color=ACCENT, button_hover_color=ACCENT_HOVER,
                      command=self._on_pause).pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(right, text="Format", font=FONT_SMALL,
                     text_color=MUTED).pack(anchor="w", padx=20, pady=(6, 0))
        self.format_var = ctk.StringVar(value="mp3")
        ctk.CTkSegmentedButton(
            right, values=["mp3", "wav"], variable=self.format_var,
            font=FONT_BODY, fg_color=SURFACE2, selected_color=ACCENT,
            selected_hover_color=ACCENT_HOVER, unselected_color=SURFACE2,
            unselected_hover_color=BORDER, text_color=TEXT).pack(fill="x", padx=20, pady=(4, 12))

        ctk.CTkLabel(right, text="Output folder", font=FONT_SMALL,
                     text_color=MUTED).pack(anchor="w", padx=20)
        out_row = ctk.CTkFrame(right, fg_color="transparent")
        out_row.pack(fill="x", padx=20, pady=(4, 14))
        self.out_entry = ctk.CTkEntry(out_row, font=FONT_BODY, fg_color=SURFACE2,
                                      border_color=BORDER, text_color=TEXT, height=38)
        self.out_entry.insert(0, str(self.output_dir))
        self.out_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(out_row, text="…", command=self._browse_output,
                      font=FONT_BODY, fg_color=SURFACE2, hover_color=BORDER,
                      text_color=TEXT, border_width=1, border_color=BORDER,
                      width=44, height=38).pack(side="left")

        self.generate_btn = ctk.CTkButton(
            right, text="▶  Generate audiobook", command=self._generate,
            font=("Segoe UI", 16, "bold"), fg_color=ACCENT,
            hover_color=ACCENT_HOVER, text_color=ACCENT_TEXT, height=52,
            corner_radius=12)
        self.generate_btn.pack(fill="x", padx=20, pady=(2, 10))

        self.progress = ctk.CTkProgressBar(right, progress_color=ACCENT,
                                           fg_color=SURFACE2, height=10)
        self.progress.pack(fill="x", padx=20, pady=(2, 6))
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(right, text="Ready.", font=FONT_SMALL,
                                         text_color=MUTED)
        self.status_label.pack(anchor="w", padx=20, pady=(0, 6))

        btn_row = ctk.CTkFrame(right, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 16))
        ctk.CTkButton(btn_row, text="Open output folder",
                      command=self._open_output, font=FONT_BODY,
                      fg_color=SURFACE2, hover_color=BORDER, text_color=TEXT,
                      border_width=1, border_color=BORDER, height=36).pack(
                          side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(btn_row, text="Play sample",
                      command=self._play_sample, font=FONT_BODY,
                      fg_color=SURFACE2, hover_color=BORDER, text_color=TEXT,
                      border_width=1, border_color=BORDER, height=36).pack(
                          side="left", fill="x", expand=True)

    # -- chapter list -------------------------------------------------------
    def _chapter_placeholder(self):
        for w in self.chapter_frame.winfo_children():
            w.destroy()
        ctk.CTkLabel(self.chapter_frame,
                     text="Chapters will appear here once you load a book.",
                     font=FONT_SMALL, text_color=MUTED).pack(pady=16)

    def _rebuild_chapters(self):
        for w in self.chapter_frame.winfo_children():
            w.destroy()
        self._chapter_voice_vars = {}
        if not self.project:
            self._chapter_placeholder()
            return
        for ch in self.project.book.chapters:
            row = ctk.CTkFrame(self.chapter_frame, fg_color=SURFACE2,
                               corner_radius=10)
            row.pack(fill="x", pady=4, padx=2)
            row.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(row, text=f"{ch.number:02d}", font=FONT_BODY,
                         text_color=ACCENT, width=34).grid(row=0, column=0,
                                                           rowspan=2,
                                                           padx=(12, 4), pady=10)
            ctk.CTkLabel(row, text=ch.title, font=FONT_BODY, text_color=TEXT,
                         anchor="w").grid(row=0, column=1, sticky="w",
                                         padx=(0, 8), pady=(10, 0))
            ctk.CTkLabel(row, text=f"{ch.words} words · ~{format_duration(ch.estimated_seconds / self.project.speed)}",
                         font=FONT_SMALL, text_color=MUTED,
                         anchor="w").grid(row=1, column=1, sticky="w",
                                         padx=(0, 8), pady=(0, 10))
            var = ctk.StringVar(value=_label_for(self.project.voice_for(ch.number)))
            self._chapter_voice_vars[ch.number] = var
            ctk.CTkOptionMenu(row, variable=var, values=VOICE_LABELS,
                              font=FONT_SMALL, fg_color=BG, button_color=ACCENT,
                              button_hover_color=ACCENT_HOVER, text_color=TEXT,
                              width=170, height=30).grid(row=0, column=2,
                                                        rowspan=2,
                                                        padx=(8, 12), pady=8)

    # -- actions ------------------------------------------------------------
    def _browse_book(self):
        path = filedialog.askopenfilename(
            title="Choose a book",
            filetypes=[("Books", "*.txt *.md *.pdf *.epub"),
                       ("Text", "*.txt"), ("Markdown", "*.md"),
                       ("PDF", "*.pdf"), ("ePub", "*.epub"),
                       ("All files", "*.*")])
        if path:
            self._load_book(path)

    def _load_book(self, path: str):
        try:
            self.project = AudiobookProject.from_file(
                path, narrator_voice=VOICE_IDS[VOICE_LABELS.index(self.narrator_var.get())],
                speed=self.speed_var.get(), pause_seconds=self.pause_var.get())
        except Exception as e:  # noqa: BLE001 - show the user the error
            self.status_label.configure(text=f"Could not load book: {e}",
                                        text_color="#F87171")
            return
        self.file_entry.delete(0, "end")
        self.file_entry.insert(0, path)
        b = self.project.book
        self.book_info.configure(
            text=f"{b.title}  ·  {b.author}\n"
                 f"{len(b.chapters)} chapters · {b.total_words} words · "
                 f"~{b.total_minutes / self.project.speed:.1f} min of narration")
        self._rebuild_chapters()
        self.status_label.configure(
            text=f"Loaded {len(b.chapters)} chapters — ready to generate.",
            text_color=GREEN)

    def _browse_output(self):
        path = filedialog.askdirectory(title="Choose output folder")
        if path:
            self.output_dir = Path(path)
            self.out_entry.delete(0, "end")
            self.out_entry.insert(0, path)

    def _open_output(self):
        out = Path(self.out_entry.get() or str(self.output_dir))
        out.mkdir(parents=True, exist_ok=True)
        webbrowser.open(str(out))

    def _play_sample(self):
        sample = Path(__file__).resolve().parent.parent / "samples" / "chapter-01.wav"
        if sample.exists():
            webbrowser.open(str(sample))
            self.status_label.configure(text="Playing the sample chapter…")
        else:
            self.status_label.configure(
                text="No sample chapter yet — generate the sample book first.",
                text_color="#F87171")

    def _on_speed(self, value):
        self.speed_label.configure(text=f"{float(value):.2f}×")
        if self.project:
            self.project.speed = float(value)
            self._rebuild_chapters()
            b = self.project.book
            self.book_info.configure(
                text=f"{b.title}  ·  {b.author}\n"
                     f"{len(b.chapters)} chapters · {b.total_words} words · "
                     f"~{b.total_minutes / self.project.speed:.1f} min of narration")

    def _on_pause(self, value):
        self.pause_label.configure(text=f"{float(value):.1f} s")
        if self.project:
            self.project.pause_seconds = float(value)

    def _sync_chapter_voices(self):
        if not self.project:
            return
        for num, var in self._chapter_voice_vars.items():
            label = var.get()
            if label in VOICE_LABELS:
                self.project.chapter_voices[num] = VOICE_IDS[VOICE_LABELS.index(label)]

    def _generate(self):
        if self._generating:
            return
        if not self.project:
            self.status_label.configure(
                text="Load a book first.", text_color="#F87171")
            return
        self._sync_chapter_voices()
        self.project.narrator_voice = VOICE_IDS[VOICE_LABELS.index(self.narrator_var.get())]
        self.project.output_format = self.format_var.get()
        out = Path(self.out_entry.get() or str(self.output_dir))
        self.output_dir = out
        self._generating = True
        self.generate_btn.configure(state="disabled", text="Generating…")
        self.progress.set(0)
        self.status_label.configure(text="Starting… (first run downloads the model)")
        engine = TTSEngine()
        project = self.project

        def worker():
            try:
                def progress(done, total, title):
                    self._msg_queue.put(("progress", done, total, title))

                project.generate(str(out), engine=engine, progress_cb=progress)
                self._msg_queue.put(("done", len(project.results)))
            except Exception as e:  # noqa: BLE001
                self._msg_queue.put(("error", str(e)))

        threading.Thread(target=worker, daemon=True).start()

    def _pump_queue(self):
        try:
            while True:
                msg = self._msg_queue.get_nowait()
                if msg[0] == "progress":
                    _, done, total, title = msg
                    self.progress.set(done / max(total, 1))
                    self.status_label.configure(
                        text=f"Narrating chapter {done}/{total}: {title}")
                elif msg[0] == "done":
                    self._generating = False
                    self.generate_btn.configure(state="normal",
                                                text="▶  Generate audiobook")
                    self.progress.set(1)
                    total = sum(r.duration_seconds for r in self.project.results)
                    self.status_label.configure(
                        text=f"Done — {msg[1]} chapters, "
                             f"{format_duration(total)} total. Files in {self.output_dir}",
                        text_color=GREEN)
                elif msg[0] == "error":
                    self._generating = False
                    self.generate_btn.configure(state="normal",
                                                text="▶  Generate audiobook")
                    self.status_label.configure(text=f"Error: {msg[1]}",
                                                text_color="#F87171")
        except queue.Empty:
            pass
        self.after(150, self._pump_queue)


def launch():
    app = AudiobookApp()
    app.mainloop()
