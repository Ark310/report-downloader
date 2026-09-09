"""Tkinter window: inputs, validation, log pane, progress bar."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import filedialog, ttk

from tkcalendar import DateEntry

from report_downloader import config as cfg_mod
from report_downloader.automation import PlaywrightAutomation
from report_downloader.events import (
    LogEvent,
    LogLevel,
    ProgressEvent,
    SummaryEvent,
    drain,
)
from report_downloader.validators import ValidationError, parse_reports, validate_inputs
from report_downloader.worker import JobSpec, run_job


def _previous_month_range(today: date) -> tuple[date, date]:
    first_of_this = today.replace(day=1)
    last_of_prev = first_of_this - timedelta(days=1)
    first_of_prev = last_of_prev.replace(day=1)
    return first_of_prev, last_of_prev


class ReportDownloaderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Report Downloader")
        root.geometry("780x720")

        self.events: queue.Queue = queue.Queue()
        self.stop_flag = threading.Event()
        self.worker_thread: threading.Thread | None = None

        self._build_ui()
        self._load_config()
        self._poll_events()

    # ---------- UI ----------
    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self.root)
        frm.pack(fill="both", expand=True, padx=10, pady=10)
        frm.columnconfigure(1, weight=1)

        row = 0
        ttk.Label(frm, text="Site URL").grid(row=row, column=0, sticky="e", **pad)
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(frm, textvariable=self.url_var)
        self.url_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        ttk.Label(frm, text="Username").grid(row=row, column=0, sticky="e", **pad)
        self.username_var = tk.StringVar()
        self.username_entry = ttk.Entry(frm, textvariable=self.username_var)
        self.username_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        ttk.Label(frm, text="Password").grid(row=row, column=0, sticky="e", **pad)
        self.password_var = tk.StringVar()
        self.password_entry = ttk.Entry(frm, textvariable=self.password_var, show="•")
        self.password_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        self.remember_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Remember credentials", variable=self.remember_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        ttk.Label(frm, text="Clients").grid(row=row, column=0, sticky="ne", **pad)
        self.clients_var = tk.StringVar()
        self.clients_entry = ttk.Entry(frm, textvariable=self.clients_var)
        self.clients_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1
        ttk.Label(frm, text="(comma-separated — one PDF per client per selected report)", foreground="#666").grid(
            row=row, column=1, sticky="w", padx=8
        )
        row += 1

        ttk.Label(frm, text="Reports").grid(row=row, column=0, sticky="ne", **pad)
        reports_frame = ttk.Frame(frm)
        reports_frame.grid(row=row, column=1, columnspan=2, sticky="w", **pad)
        self.total_effort_var = tk.BooleanVar(value=True)
        self.momentum_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            reports_frame,
            text="Total Effort  (Client Time Dashboard V5)",
            variable=self.total_effort_var,
        ).pack(anchor="w")
        ttk.Checkbutton(
            reports_frame,
            text="Momentum  (Client Momentum Dashboard V4)",
            variable=self.momentum_var,
        ).pack(anchor="w")
        row += 1

        ttk.Label(frm, text="Start date").grid(row=row, column=0, sticky="e", **pad)
        start_default, end_default = _previous_month_range(date.today())
        self.start_picker = DateEntry(frm, date_pattern="yyyy-mm-dd")
        self.start_picker.set_date(start_default)
        self.start_picker.grid(row=row, column=1, sticky="w", **pad)
        ttk.Label(frm, text="End date").grid(row=row, column=1, sticky="e", padx=200)
        self.end_picker = DateEntry(frm, date_pattern="yyyy-mm-dd")
        self.end_picker.set_date(end_default)
        self.end_picker.grid(row=row, column=2, sticky="w", **pad)
        row += 1

        ttk.Label(frm, text="Output folder").grid(row=row, column=0, sticky="e", **pad)
        self.output_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.output_var).grid(row=row, column=1, sticky="we", **pad)
        ttk.Button(frm, text="Browse…", command=self._browse).grid(row=row, column=2, **pad)
        row += 1

        self.show_browser_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, text="Show browser window", variable=self.show_browser_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        ttk.Separator(frm, orient="horizontal").grid(
            row=row, column=0, columnspan=3, sticky="we", pady=8
        )
        row += 1

        self.progress_bar = ttk.Progressbar(frm, mode="determinate", maximum=1)
        self.progress_bar.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        row += 1
        self.progress_report_label = ttk.Label(frm, text="")
        self.progress_report_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)
        row += 1
        self.progress_client_label = ttk.Label(frm, text="Idle")
        self.progress_client_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)
        row += 1

        log_frame = ttk.LabelFrame(frm, text="Progress log")
        log_frame.grid(row=row, column=0, columnspan=3, sticky="nsew", **pad)
        frm.rowconfigure(row, weight=1)
        # Keep state="normal" so Ctrl+C and selection work natively; block edits via key binding.
        self.log_text = tk.Text(log_frame, height=14, wrap="word", undo=False)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.tag_config("error", foreground="#a00")
        self._make_log_readonly()
        row += 1

        button_frame = ttk.Frame(frm)
        button_frame.grid(row=row, column=0, columnspan=3, pady=10)
        self.start_btn = ttk.Button(button_frame, text="Start", command=self._on_start)
        self.start_btn.pack(side="left", padx=10)
        self.stop_btn = ttk.Button(button_frame, text="Stop", command=self._on_stop, state="disabled")
        self.stop_btn.pack(side="left", padx=10)
        self.copy_btn = ttk.Button(button_frame, text="Copy log", command=self._copy_log)
        self.copy_btn.pack(side="left", padx=10)
        self.save_log_btn = ttk.Button(button_frame, text="Save log…", command=self._save_log)
        self.save_log_btn.pack(side="left", padx=10)

        self.error_label = ttk.Label(frm, text="", foreground="#a00")
        row += 1
        self.error_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)

    # ---------- Config ----------
    def _load_config(self) -> None:
        try:
            cfg = cfg_mod.load()
        except Exception:
            cfg = cfg_mod.Config()
        self.url_var.set(cfg.url or "http://reports.contoso.example/")
        self.username_var.set(cfg.username)
        self.password_var.set(cfg.password)
        self.remember_var.set(cfg.remember)
        self.output_var.set(cfg.last_output_folder)

    def _save_config(self) -> None:
        cfg_mod.save(
            cfg_mod.Config(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                last_output_folder=self.output_var.get(),
                remember=self.remember_var.get(),
            )
        )

    # ---------- Handlers ----------
    def _browse(self) -> None:
        folder = filedialog.askdirectory(initialdir=self.output_var.get() or str(Path.home()))
        if folder:
            self.output_var.set(folder)

    def _on_start(self) -> None:
        self.error_label.config(text="")
        try:
            clients = validate_inputs(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                clients_raw=self.clients_var.get(),
                start_date=self.start_picker.get_date(),
                end_date=self.end_picker.get_date(),
                output_folder=self.output_var.get(),
            )
            reports = parse_reports(
                total_effort=self.total_effort_var.get(),
                momentum=self.momentum_var.get(),
            )
        except ValidationError as e:
            self.error_label.config(text=e.message)
            return

        self._save_config()
        self.stop_flag.clear()
        self._clear_log()
        self.progress_bar.config(value=0, maximum=max(len(clients), 1))

        spec = JobSpec(
            url=self.url_var.get(),
            username=self.username_var.get(),
            password=self.password_var.get(),
            clients=clients,
            reports=reports,
            start_date=self.start_picker.get_date(),
            end_date=self.end_picker.get_date(),
            output_dir=Path(self.output_var.get()),
            headless=not self.show_browser_var.get(),
        )

        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def _target() -> None:
            run_job(spec, PlaywrightAutomation(), self.events, self.stop_flag)

        self.worker_thread = threading.Thread(target=_target, daemon=True)
        self.worker_thread.start()

    def _on_stop(self) -> None:
        self.stop_flag.set()
        self.stop_btn.config(state="disabled")

    # ---------- Event pump ----------
    def _poll_events(self) -> None:
        for ev in drain(self.events):
            if isinstance(ev, LogEvent):
                self._append_log(ev.message, error=ev.level == LogLevel.ERROR)
            elif isinstance(ev, ProgressEvent):
                self.progress_bar.config(maximum=ev.total, value=ev.current)
                if ev.report_total > 1:
                    self.progress_report_label.config(
                        text=f"Report {ev.report_current} of {ev.report_total} — {ev.report_label}"
                    )
                else:
                    self.progress_report_label.config(text=ev.report_label)
                self.progress_client_label.config(
                    text=f"Org {ev.current} of {ev.total} — {ev.label}"
                )
            elif isinstance(ev, SummaryEvent):
                self._on_done()
        self.root.after(100, self._poll_events)

    def _on_done(self) -> None:
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.progress_report_label.config(text="")
        self.progress_client_label.config(text="Idle")

    # ---------- Log ----------
    def _make_log_readonly(self) -> None:
        """Block edits in the log widget while keeping selection + Ctrl+C working."""
        allowed = {"<Control-c>", "<Control-C>", "<Control-a>", "<Control-A>", "<Control-Insert>"}

        def block_edit(event):
            # Allow navigation, selection, and copy shortcuts; block typing/paste/cut.
            seq = event.keysym
            if event.state & 0x4:  # Control held
                if event.keysym in ("c", "C", "a", "A", "Insert"):
                    return None  # allow
                return "break"  # block ctrl+v, ctrl+x, ctrl+z, etc.
            if seq in ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next", "Shift_L", "Shift_R", "Control_L", "Control_R"):
                return None
            return "break"

        self.log_text.bind("<Key>", block_edit)
        # Also block paste-on-middle-click and drag-drop
        self.log_text.bind("<<Paste>>", lambda e: "break")
        self.log_text.bind("<<Cut>>", lambda e: "break")

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", "end")

    def _append_log(self, msg: str, *, error: bool = False) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}\n"
        if error:
            self.log_text.insert("end", line, "error")
        else:
            self.log_text.insert("end", line)
        self.log_text.see("end")

    def _copy_log(self) -> None:
        text = self.log_text.get("1.0", "end-1c")
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        # Keep clipboard contents available after the app closes
        self.root.update()

    def _save_log(self) -> None:
        from tkinter import filedialog
        from datetime import datetime as _dt
        default_name = f"report_downloader_{_dt.now():%Y%m%d_%H%M%S}.log"
        path = filedialog.asksaveasfilename(
            defaultextension=".log",
            initialfile=default_name,
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        text = self.log_text.get("1.0", "end-1c")
        Path(path).write_text(text, encoding="utf-8")


def launch_gui() -> None:
    root = tk.Tk()
    ReportDownloaderApp(root)
    root.mainloop()
