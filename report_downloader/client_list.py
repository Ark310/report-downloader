"""The main window's client checklist — the roster, rendered as checkboxes.

Replaces the comma-separated text field. Ticking a client writes the roster
immediately, because the tick IS the roster's `included` flag: what the user
last chose is what they see the next time they open the app, with no second
piece of state to drift out of sync.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from report_downloader import roster
from report_downloader.branding import palette

ROW_HEIGHT = 24          # px per checkbox row, for sizing the scroll canvas


class ClientChecklist(ttk.LabelFrame):
    def __init__(self, master: tk.Misc, *, on_manage: Callable[[], None],
                 rows: int = 8) -> None:
        super().__init__(master, text="Clients")
        self._on_manage = on_manage
        self._entries: list[roster.ClientEntry] = []
        self._vars: list[tk.BooleanVar] = []
        # Set by reload() when the roster file exists but load_roster()
        # refuses to parse it. While this is set, _sync_and_save() must not
        # reach roster.save_roster() — see the module and reload() docs.
        self._load_error: str | None = None
        # Set while a bulk operation (set_all) is in flight, so the per-var
        # write trace does not fire one save per checkbox — 32 saves for one
        # "Select all" click, each a temp-file create/write/replace since
        # save_roster became atomic. A single flag is enough: bulk operations
        # are synchronous and never nest.
        self._suspend_save = False

        self.count_var = tk.StringVar(value="")
        self.error_var = tk.StringVar(value="")

        # A Canvas is the only way to scroll a column of Tk widgets: the inner
        # frame is a canvas window whose scrollregion tracks its size.
        self._body = body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=palette.SNUG, pady=palette.TIGHT)

        # tk.Canvas is not a ttk widget, so apply_theme()'s styling does not
        # reach it — its background is set explicitly to match every ttk
        # surface in the app.
        self._canvas = tk.Canvas(body, height=rows * ROW_HEIGHT,
                                 highlightthickness=0, bg=palette.PAPER)
        scroll = ttk.Scrollbar(body, orient="vertical",
                               command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=scroll.set)
        self._canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self._rows = ttk.Frame(self._canvas)
        self._window = self._canvas.create_window((0, 0), window=self._rows,
                                                  anchor="nw")
        self._rows.bind("<Configure>", self._on_rows_resized)
        self._canvas.bind("<Configure>", self._on_canvas_resized)

        self._error_label = ttk.Label(self, textvariable=self.error_var,
                                      style="Error.TLabel")
        # Wrap to whatever width the label is actually given rather than a
        # guessed pixel count — the message names a full file path, which
        # varies a lot in length.
        self._error_label.bind(
            "<Configure>", lambda e: self._error_label.configure(wraplength=e.width))
        # Packed only when there is something to show — reload() controls
        # this, so a healthy roster never carries an empty reserved row.

        controls = ttk.Frame(self)
        controls.pack(fill="x", padx=palette.SNUG, pady=(0, palette.SNUG))
        self.select_all_button = ttk.Button(controls, text="Select all",
                                            command=lambda: self.set_all(True))
        self.select_all_button.pack(side="left")
        self.select_none_button = ttk.Button(controls, text="Select none",
                                             command=lambda: self.set_all(False))
        self.select_none_button.pack(side="left", padx=(palette.SNUG, 0))
        self.manage_button = ttk.Button(controls, text="Manage clients…",
                                        command=self._on_manage)
        self.manage_button.pack(side="left", padx=(palette.ROOMY, 0))
        ttk.Label(controls, textvariable=self.count_var,
                  style="Muted.TLabel").pack(side="right")

        self.reload()

    # --- public surface ----------------------------------------------------

    @property
    def entries(self) -> list[roster.ClientEntry]:
        return self._entries

    def selected_names(self) -> list[str]:
        return [e.name for e in self._entries if e.included]

    def reload(self) -> None:
        """Re-read the roster from disk and rebuild the rows.

        A corrupt roster file must not take the window down with it: this
        widget is built inside ReportDownloaderApp.__init__, which launch_gui
        runs inside the startup splash's context manager. An uncaught
        exception here closes the splash correctly but then kills a
        *windowed* exe — the app flashes and vanishes with no console for a
        traceback to land in. So the failure is caught, the checklist is left
        empty, and roster.py's own explanation (which names the path, says
        what is wrong, and confirms nothing was overwritten) is shown in the
        widget where the user can actually read it.

        The same failure also has to stop **Select all** / **Select none**
        from reaching roster.save_roster(): those buttons are the only save
        path this widget has (there is no separate Save button to lock, the
        way RosterDialog has), and saving an empty in-memory list would
        overwrite the very file load_roster() just refused to destroy.
        self._load_error records that for _sync_and_save() to check, and
        _update_bulk_buttons() reflects it in the two buttons' enabled state.
        """
        self._hide_error()
        self._load_error = None
        try:
            self._entries = roster.load_roster()
        except roster.RosterFileUnreadable as exc:
            self._entries = []
            self._load_error = str(exc)
            self._show_error(str(exc))
        self._rebuild()
        self._update_bulk_buttons()

    def set_all(self, included: bool) -> None:
        self._suspend_save = True
        try:
            for var in self._vars:
                var.set(included)
        finally:
            self._suspend_save = False
        self._sync_and_save()

    # --- internals ---------------------------------------------------------

    def _rebuild(self) -> None:
        for child in self._rows.winfo_children():
            child.destroy()
        self._vars = []
        for entry in self._entries:
            var = tk.BooleanVar(value=entry.included)
            var.trace_add("write", lambda *_: self._on_var_written())
            ttk.Checkbutton(self._rows, text=entry.name, variable=var).pack(
                anchor="w", pady=1)
            self._vars.append(var)
        self._update_count()

    def _on_var_written(self) -> None:
        # During set_all(), every var is written in a loop; saving here would
        # mean one atomic temp-file-plus-replace per checkbox for a single
        # click. set_all() saves once itself after the loop finishes.
        if self._suspend_save:
            return
        self._sync_and_save()

    def _sync_and_save(self) -> None:
        # Load-bearing: while the roster failed to load, self._entries is
        # always [], so this loop and save would just be a no-op write of an
        # empty roster — but it is precisely that write which would destroy
        # the unreadable file for good, so it is refused explicitly rather
        # than relying on there being nothing to sync.
        if self._load_error is not None:
            return
        for entry, var in zip(self._entries, self._vars):
            entry.included = bool(var.get())
        # The checkbox already shows the new state by the time this runs
        # (the write trace that reaches here fires after the BooleanVar is
        # set), so the count is kept in step with what's on screen whether
        # or not the save below actually lands on disk.
        self._update_count()
        try:
            roster.save_roster(self._entries)
        except OSError as exc:
            # In a console=False build sys.stderr is None, so an unhandled
            # OSError here (OneDrive holding the file, antivirus, a roaming
            # profile) would vanish silently: the checkbox already shows the
            # new state and nothing on screen says the write failed. This is
            # the checklist's only save path and it has no separate "Saved"
            # confirmation to withhold the way RosterDialog does — the error
            # banner is the only way this widget can say the tick didn't
            # stick. Not retried: the user can just try the click again.
            self._show_error(f"Could not save — your change was not written: {exc}")
            return
        self._hide_error()

    def _show_error(self, message: str) -> None:
        self.error_var.set(message)
        if self._error_label.winfo_manager() != "pack":
            self._error_label.pack(fill="x", padx=palette.SNUG,
                                   pady=(0, palette.TIGHT), before=self._body)

    def _hide_error(self) -> None:
        self.error_var.set("")
        self._error_label.pack_forget()

    def _update_bulk_buttons(self) -> None:
        state = "disabled" if self._load_error is not None else "normal"
        self.select_all_button.configure(state=state)
        self.select_none_button.configure(state=state)

    def _update_count(self) -> None:
        self.count_var.set(
            f"{len(self.selected_names())} of {len(self._entries)} selected")

    def _on_rows_resized(self, _event: tk.Event) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_resized(self, event: tk.Event) -> None:
        # Without this the inner frame keeps its requested width and the
        # checkboxes sit in a narrow column on the left of a wide canvas.
        self._canvas.itemconfigure(self._window, width=event.width)
