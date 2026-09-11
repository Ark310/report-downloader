"""Tkinter window: inputs, validation, log pane, progress bar."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import filedialog, ttk

from tkcalendar import DateEntry

from report_downloader import __version__
from report_downloader import config as cfg_mod
from report_downloader import folders
from report_downloader.branding import assets, palette
from report_downloader.client_list import ClientChecklist
from report_downloader.events import (
    LogEvent,
    LogLevel,
    ProgressEvent,
    SummaryEvent,
    drain,
)
from report_downloader.validators import ValidationError, parse_reports, validate_inputs


# Room the window manager takes that winfo_screenheight() still reports as
# screen: the title bar plus the taskbar. Measured on the 1289x859 display
# this was reported broken on, where a hard-coded 780-tall window left the
# Start button permanently below the bottom edge with no way to reach it.
SCREEN_CHROME_PX = 80

# Floors, so a misreported or genuinely tiny screen yields a window that is
# still usable. Overflow is the scrollbar's job, not the geometry's.
MIN_WINDOW_W = 640
MIN_WINDOW_H = 420

DEFAULT_WINDOW_W = 820
DEFAULT_WINDOW_H = 780


def fit_to_screen(
    desired_w: int, desired_h: int, *, screen_w: int, screen_h: int
) -> tuple[int, int]:
    """Shrink a desired window size to what the screen can actually show.

    Pure arithmetic so the rule is testable without a display. Height is the
    one that bites — the form is tall and laptop screens are short — but the
    same clamp applies to width for completeness.
    """
    width = min(desired_w, max(MIN_WINDOW_W, screen_w - SCREEN_CHROME_PX))
    height = min(desired_h, max(MIN_WINDOW_H, screen_h - SCREEN_CHROME_PX))
    return max(width, MIN_WINDOW_W), max(height, MIN_WINDOW_H)


def _previous_month_range(today: date) -> tuple[date, date]:
    first_of_this = today.replace(day=1)
    last_of_prev = first_of_this - timedelta(days=1)
    first_of_prev = last_of_prev.replace(day=1)
    return first_of_prev, last_of_prev


class ReportDownloaderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title(f"Report Downloader v{__version__}")
        width, height = fit_to_screen(
            DEFAULT_WINDOW_W, DEFAULT_WINDOW_H,
            screen_w=root.winfo_screenwidth(),
            screen_h=root.winfo_screenheight(),
        )
        root.geometry(f"{width}x{height}")
        root.minsize(MIN_WINDOW_W, MIN_WINDOW_H)

        self.events: queue.Queue = queue.Queue()
        self.stop_flag = threading.Event()
        self.worker_thread: threading.Thread | None = None

        self._build_ui()
        self._load_config()
        self._poll_events()

    def _build_scroll_region(self) -> ttk.Frame:
        """Put the form in a scrollable canvas and return the frame to fill.

        The form is taller than a laptop screen. Before this it was packed
        straight into the root at a fixed 780px, so on a short display the
        Start button sat below the bottom edge with no way to reach it — the
        app could be configured but not run.

        The masthead is deliberately NOT inside this canvas: branding stays
        pinned while the form scrolls under it.
        """
        holder = ttk.Frame(self.root)
        holder.pack(fill="both", expand=True)

        self.form_canvas = tk.Canvas(holder, highlightthickness=0,
                                     bg=palette.PAPER)
        scroll = ttk.Scrollbar(holder, orient="vertical",
                               command=self.form_canvas.yview)
        self.form_canvas.configure(yscrollcommand=scroll.set)
        self.form_canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        inner = ttk.Frame(self.form_canvas, padding=10)
        self._form_window = self.form_canvas.create_window(
            (0, 0), window=inner, anchor="nw")

        inner.bind(
            "<Configure>",
            lambda e: self.form_canvas.configure(
                scrollregion=self.form_canvas.bbox("all")),
        )
        # Without this the form keeps its requested width and sits in a narrow
        # column against the left edge of a wider canvas.
        self.form_canvas.bind(
            "<Configure>",
            lambda e: self.form_canvas.itemconfigure(self._form_window,
                                                     width=e.width),
        )
        # bind_all, not bind: the pointer is almost always over a child widget
        # (an entry, the log pane) rather than the canvas itself, and a wheel
        # event delivered to a child never reaches the canvas.
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        return inner

    def _on_mousewheel(self, event: tk.Event) -> None:
        """Scroll the form, unless the pointer is over a widget that scrolls
        itself — the log pane and the client checklist have their own views
        and stealing their wheel events would make them unusable."""
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            if isinstance(widget, (tk.Text, tk.Listbox)) or widget is getattr(
                self, "_client_list_canvas", None
            ):
                return
            if widget is self.form_canvas:
                break
            widget = getattr(widget, "master", None)
        self.form_canvas.yview_scroll(-event.delta // 120, "units")

    def _build_masthead(self) -> None:
        """A light header with the logo, product name and version.

        The ground is near-white, not BRAND. The logo's ink is dark navy;
        painting the medium-blue brand behind it is dark-on-medium and reads
        muddy. The brand colour goes to the 3px rule and the title instead,
        which keeps the branding while letting the logo read as designed.
        """
        bar = tk.Frame(self.root, bg=palette.HEADER_BG)
        bar.pack(fill="x", side="top")
        # Held so the layout tests can assert the masthead is NOT inside the
        # scrolling canvas — the branding stays pinned while the form scrolls.
        self.masthead = bar

        inner = tk.Frame(bar, bg=palette.HEADER_BG)
        inner.pack(fill="x", padx=palette.LOOSE, pady=palette.ROOMY)

        logo_file = assets.logo_path()
        if logo_file is not None:
            try:
                image = tk.PhotoImage(file=str(logo_file))
                factor = max(1, image.height() // palette.LOGO_HEIGHT)
                image = image.subsample(factor, factor)
                label = tk.Label(inner, image=image, bg=palette.HEADER_BG,
                                 borderwidth=0)
                # Tk garbage-collects an image with no live reference and
                # renders a blank box. The widget holds it.
                label.image = image
                label.pack(side="left", padx=(0, palette.ROOMY))
            except tk.TclError:
                pass          # an unreadable PNG is cosmetic, never fatal

        text = tk.Frame(inner, bg=palette.HEADER_BG)
        text.pack(side="left", anchor="w")
        tk.Label(text, text="Report Downloader", bg=palette.HEADER_BG,
                 fg=palette.BRAND_DEEP,
                 font=palette.font(palette.HEADING_PX, "bold")).pack(anchor="w")
        tk.Label(text, text=f"Version {__version__}", bg=palette.HEADER_BG,
                 fg=palette.MUTED,
                 font=palette.font(palette.CAPTION_PX)).pack(anchor="w")

        tk.Frame(self.root, bg=palette.BRAND, height=3).pack(fill="x", side="top")

    def _build_ui(self) -> None:
        self._build_masthead()
        pad = {"padx": palette.SNUG, "pady": palette.TIGHT}
        frm = self._build_scroll_region()
        frm.columnconfigure(1, weight=1)

        row = 0
        ttk.Label(frm, text="Site URL").grid(row=row, column=0, sticky="e", **pad)
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(frm, textvariable=self.url_var)
        self.url_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        ttk.Label(frm, text="Username").grid(row=row, column=0, sticky="e", **pad)
        self.username_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.username_var).grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        ttk.Label(frm, text="Password").grid(row=row, column=0, sticky="e", **pad)
        self.password_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.password_var, show="•").grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        self.remember_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Remember credentials", variable=self.remember_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        self.client_list = ClientChecklist(frm, on_manage=self._on_manage_clients)
        self.client_list.grid(row=row, column=0, columnspan=3, sticky="nsew", **pad)
        row += 1

        ttk.Label(frm, text="Reports").grid(row=row, column=0, sticky="ne", **pad)
        reports_frame = ttk.Frame(frm)
        reports_frame.grid(row=row, column=1, columnspan=2, sticky="w", **pad)
        self.total_effort_var = tk.BooleanVar(value=True)
        self.momentum_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(reports_frame, text="Total Effort  (Client Time Dashboard V5)", variable=self.total_effort_var).pack(anchor="w")
        ttk.Checkbutton(reports_frame, text="Momentum  (Client Momentum Dashboard V4)", variable=self.momentum_var).pack(anchor="w")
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

        # --- Save locations ---
        loc_frame = ttk.LabelFrame(frm, text="Save locations")
        loc_frame.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        loc_frame.columnconfigure(1, weight=1)
        row += 1

        # --- auto-create ---
        # One folder picked here creates all four below, so starting a new
        # reporting month is one click instead of four Browse dialogs.
        self.output_parent_var = tk.StringVar()
        ttk.Label(loc_frame, text="Create folders in:").grid(
            row=0, column=0, sticky="e", **pad)
        ttk.Entry(loc_frame, textvariable=self.output_parent_var).grid(
            row=0, column=1, sticky="we", **pad)
        ttk.Button(
            loc_frame, text="Choose folder…",
            command=self._on_choose_output_parent,
        ).grid(row=0, column=2, **pad)

        self.folder_status_var = tk.StringVar(value="")
        self.folder_status_label = ttk.Label(
            loc_frame, textvariable=self.folder_status_var, style="Muted.TLabel")
        self.folder_status_label.grid(row=1, column=1, columnspan=2,
                                      sticky="w", padx=palette.SNUG)
        self.folder_status_label.bind(
            "<Configure>",
            lambda e: self.folder_status_label.configure(wraplength=e.width),
        )
        ttk.Separator(loc_frame, orient="horizontal").grid(
            row=2, column=0, columnspan=3, sticky="we", pady=palette.SNUG)

        folder_rows = [
            ("Total Effort PDF:",   "output_effort_pdf_var"),
            ("Total Effort Excel:", "output_effort_excel_var"),
            ("Momentum:",           "output_momentum_var"),
            ("Billing output:",     "output_billing_var"),
        ]
        for offset, (label_text, var_name) in enumerate(folder_rows):
            loc_row = offset + 3
            setattr(self, var_name, tk.StringVar())
            var = getattr(self, var_name)
            ttk.Label(loc_frame, text=label_text).grid(row=loc_row, column=0, sticky="e", **pad)
            ttk.Entry(loc_frame, textvariable=var).grid(row=loc_row, column=1, sticky="we", **pad)
            ttk.Button(
                loc_frame, text="Browse…",
                command=lambda v=var: self._browse_for(v),
            ).grid(row=loc_row, column=2, **pad)

        self.show_browser_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, text="Show browser window", variable=self.show_browser_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        ttk.Separator(frm, orient="horizontal").grid(row=row, column=0, columnspan=3, sticky="we", pady=8)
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
        self.log_text = tk.Text(log_frame, height=12, wrap="word", undo=False)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.tag_config("error", foreground="#a00")
        self.log_text.tag_config("warning", foreground="#b07000")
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

    def _load_config(self) -> None:
        try:
            cfg = cfg_mod.load()
        except Exception:
            cfg = cfg_mod.Config()
        self.url_var.set(cfg.url or "http://reports.contoso.example/")
        self.username_var.set(cfg.username)
        self.password_var.set(cfg.password)
        self.remember_var.set(cfg.remember)
        self.output_effort_pdf_var.set(cfg.output_folder_effort_pdf)
        self.output_effort_excel_var.set(cfg.output_folder_effort_excel)
        self.output_momentum_var.set(cfg.output_folder_momentum)
        self.output_billing_var.set(cfg.output_folder_billing)

    def _save_config(self) -> None:
        cfg_mod.save(
            cfg_mod.Config(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                remember=self.remember_var.get(),
                output_folder_effort_pdf=self.output_effort_pdf_var.get(),
                output_folder_effort_excel=self.output_effort_excel_var.get(),
                output_folder_momentum=self.output_momentum_var.get(),
                output_folder_billing=self.output_billing_var.get(),
            )
        )

    def _on_choose_output_parent(self) -> None:
        """Create the four save locations inside a folder the user picks.

        Overwrites whatever the four fields held: picking a parent is an
        instruction, not a suggestion. Existing folders are reused, so
        re-picking the same month is safe and keeps last month's files.

        A failure leaves every field untouched and says why — the alternative
        is the user pressing Start against four blank paths with no idea the
        creation silently did nothing.
        """
        chosen = filedialog.askdirectory(
            initialdir=self.output_parent_var.get() or str(Path.home()))
        if not chosen:
            return

        try:
            created = folders.create_output_folders(chosen)
        except folders.FolderCreationFailed as exc:
            self.folder_status_label.configure(style="Error.TLabel")
            self.folder_status_var.set(str(exc))
            return

        self.output_parent_var.set(chosen)
        for var, path in zip(
            (
                self.output_effort_pdf_var,
                self.output_effort_excel_var,
                self.output_momentum_var,
                self.output_billing_var,
            ),
            created,
        ):
            var.set(str(path))

        self.folder_status_label.configure(style="Ok.TLabel")
        self.folder_status_var.set(
            f"✓ Ready — {len(created)} folders created or reused in {chosen}")

    def _browse_for(self, var: tk.StringVar) -> None:
        folder = filedialog.askdirectory(initialdir=var.get() or str(Path.home()))
        if folder:
            var.set(folder)

    def _on_manage_clients(self) -> None:
        from report_downloader.roster_dialog import RosterDialog

        dialog = RosterDialog(self.root)
        dialog.grab_set()
        self.root.wait_window(dialog)
        self.client_list.reload()

    def _on_start(self) -> None:
        self.error_label.config(text="")

        if self.client_list._load_error is not None:
            # With an unreadable roster, selected_names() is always [], which
            # validate_clients() cannot tell apart from an ordinary empty
            # selection — so without this check, Start would answer a broken
            # roster file with "Tick at least one client", asking the user to
            # do something there is no way to do. The roster's own
            # explanation (already shown in the checklist's banner) is the
            # message that actually helps.
            self.error_label.config(text=self.client_list._load_error)
            return

        try:
            clients = validate_inputs(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                clients=self.client_list.selected_names(),
                start_date=self.start_picker.get_date(),
                end_date=self.end_picker.get_date(),
                output_folder_effort_pdf=self.output_effort_pdf_var.get(),
                output_folder_effort_excel=self.output_effort_excel_var.get(),
                output_folder_momentum=self.output_momentum_var.get(),
                output_folder_billing=self.output_billing_var.get(),
                total_effort=self.total_effort_var.get(),
                momentum=self.momentum_var.get(),
            )
            reports = parse_reports(
                total_effort=self.total_effort_var.get(),
                momentum=self.momentum_var.get(),
            )
        except ValidationError as e:
            self.error_label.config(text=e.message)
            return

        # Imported here, not at module scope: Playwright and openpyxl together
        # are the slowest imports in the app, and nothing renders until every
        # module-scope import has finished. Start is the first moment either is
        # actually needed. Deferred until after validation too, so an invalid
        # form returns instantly instead of paying this cost only to be
        # rejected. The status line + update_idletasks() below make sure the
        # multi-second pause this causes on the happy path is explained on
        # screen rather than just freezing the window with no feedback.
        self.progress_client_label.config(text="Starting browser engine…")
        self.root.update_idletasks()
        from report_downloader.automation import PlaywrightAutomation
        from report_downloader.worker import JobSpec, run_job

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
            output_dir_effort_pdf=Path(self.output_effort_pdf_var.get()),
            output_dir_effort_excel=Path(self.output_effort_excel_var.get()),
            output_dir_momentum=Path(self.output_momentum_var.get()),
            output_dir_billing=Path(self.output_billing_var.get()),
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

    def _poll_events(self) -> None:
        for ev in drain(self.events):
            if isinstance(ev, LogEvent):
                self._append_log(ev.message, level=ev.level)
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

    def _make_log_readonly(self) -> None:
        def block_edit(event):
            if event.state & 0x4:
                if event.keysym in ("c", "C", "a", "A", "Insert"):
                    return None
                return "break"
            if event.keysym in ("Left", "Right", "Up", "Down", "Home", "End",
                                "Prior", "Next", "Shift_L", "Shift_R",
                                "Control_L", "Control_R"):
                return None
            return "break"

        self.log_text.bind("<Key>", block_edit)
        self.log_text.bind("<<Paste>>", lambda e: "break")
        self.log_text.bind("<<Cut>>", lambda e: "break")

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", "end")

    def _append_log(self, msg: str, *, level: LogLevel = LogLevel.INFO) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}\n"
        if level == LogLevel.ERROR:
            self.log_text.insert("end", line, "error")
        elif level == LogLevel.WARNING:
            self.log_text.insert("end", line, "warning")
        else:
            self.log_text.insert("end", line)
        self.log_text.see("end")

    def _copy_log(self) -> None:
        text = self.log_text.get("1.0", "end-1c")
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()

    def _save_log(self) -> None:
        default_name = f"report_downloader_{datetime.now():%Y%m%d_%H%M%S}.log"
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
    from report_downloader.splash import show_status, startup_splash

    root = tk.Tk()
    # Hidden until the window is built, or an empty grey root frame sits
    # behind the splash for as long as startup takes.
    root.withdraw()
    palette.apply_theme(root)

    icon_file = assets.icon_path()
    if icon_file is not None:
        try:
            root.iconbitmap(str(icon_file))
        except tk.TclError:
            pass          # a missing window icon is cosmetic

    # The splash is closed by the context manager on the way out, including
    # when building the window raises — otherwise a startup failure leaves a
    # branded rectangle on screen with no window and no error behind it.
    with startup_splash(root) as splash:
        show_status(splash, "Loading client roster…")
        ReportDownloaderApp(root)
        show_status(splash, "Ready")

    root.deiconify()
    root.mainloop()
