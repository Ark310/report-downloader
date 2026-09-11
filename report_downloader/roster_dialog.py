"""The Manage clients dialog — add, rename and remove, with confirmations.

Two kinds of confirmation, deliberately:

* Add, rename and save confirm INLINE, in a status line under the list. This
  dialog exists for bulk editing, and a modal popped for every add would be
  tiresome enough that the user stops reading it.
* Remove asks in a REAL modal first, because it destroys a name that exists
  nowhere else, and an inline "are you sure" is not a gate.

`confirm` and `prompt` are injected so the tests can drive the dialog without
opening a modal — a modal in a test suite hangs the run with nothing to click.

An unreadable roster file (broken JSON, or valid JSON in the wrong shape) is
caught here rather than left to escape __init__: a dialog that throws while
opening is exactly as dead an end as one that never appears, and it is also
the one screen where the user could actually fix the problem. The dialog then
opens with an empty list and the reason shown inline, and Save refuses to
write for the rest of this dialog's life — writing the empty (or rebuilt)
in-memory list would overwrite the very file load_roster() refused to
destroy, which is the precise disaster roster.py exists to prevent. The user
has to fix or move the file outside the dialog and reopen it; there is no way
to "unlock" Save from within a dialog that never had a trustworthy starting
point.

That explanation has to stay legible once shown: _clear_status() restores it
rather than blanking to "" whenever an unrelated action is cancelled, since
it is the only on-screen reason Save is locked; and an actual Save click
while it's showing leads with "Save refused" so the click visibly did
something, rather than silently redisplaying text already on screen.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, simpledialog, ttk

from report_downloader import roster
from report_downloader.branding import palette


class RosterDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, *,
                 confirm: Callable[..., bool] | None = None,
                 prompt: Callable[..., str | None] | None = None) -> None:
        super().__init__(master)
        self.title("Manage clients")
        self.transient(master)
        self.resizable(False, True)

        self._confirm = confirm or messagebox.askyesno
        self._prompt = prompt or simpledialog.askstring
        self.dirty = False

        # A file that exists but load_roster() refuses to parse (broken JSON,
        # or valid JSON with the wrong shape) must not take this dialog down
        # with it — see the module docstring. self._load_error, once set,
        # blocks do_save() for the rest of this dialog's life.
        self._load_error: str | None = None
        try:
            self.entries: list[roster.ClientEntry] = roster.load_roster()
        except roster.RosterFileUnreadable as exc:
            self.entries = []
            self._load_error = str(exc)

        self.status_var = tk.StringVar(value="")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=palette.LOOSE, pady=palette.ROOMY)

        self.listbox = tk.Listbox(body, height=14, width=34, exportselection=False,
                                  activestyle="none", borderwidth=1,
                                  highlightthickness=1,
                                  highlightcolor=palette.BRAND,
                                  selectbackground=palette.SURFACE,
                                  selectforeground=palette.INK)
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")

        buttons = ttk.Frame(body)
        buttons.pack(side="left", fill="y", padx=(palette.ROOMY, 0))
        for text, command in (("Add…", self.do_add),
                              ("Rename…", self.do_rename),
                              ("Remove", self.do_remove)):
            ttk.Button(buttons, text=text, command=command, width=12).pack(
                anchor="n", pady=(0, palette.SNUG))
        ttk.Separator(buttons, orient="horizontal").pack(fill="x",
                                                         pady=palette.SNUG)
        ttk.Button(buttons, text="Save", command=self.do_save, width=12).pack(
            anchor="n", pady=(0, palette.SNUG))
        ttk.Button(buttons, text="Close", command=self.do_close, width=12).pack(
            anchor="n")

        self.status_label = ttk.Label(self, textvariable=self.status_var,
                                      style="Ok.TLabel")
        self.status_label.pack(fill="x", padx=palette.LOOSE,
                               pady=(0, palette.ROOMY))
        # Wrap to whatever width the label is actually given rather than a
        # guessed pixel count — the load-error message names a full file
        # path, this dialog is .resizable(False, ...) so the user cannot
        # widen it to read the rest, and this status line is precisely the
        # screen they need to read to fix the problem. Mirrors
        # client_list.py's error label, which solved the same problem.
        self.status_label.bind(
            "<Configure>", lambda e: self.status_label.configure(wraplength=e.width))

        self.protocol("WM_DELETE_WINDOW", self.do_close)
        self._refresh()
        if self._load_error is not None:
            self._error(self._load_error)

    # --- actions -----------------------------------------------------------

    def do_add(self) -> None:
        name = self._prompt("Add client", "Client name:", parent=self)
        if name is None:
            self._clear_status()
            return
        try:
            self.entries = roster.add_client(self.entries, name)
        except roster.RosterError as exc:
            self._error(str(exc))
            return
        self._changed(f'✓ Added "{name.strip()}"')

    def do_rename(self) -> None:
        current = self.selected_name()
        if current is None:
            self._error("Select a client to rename.")
            return
        new = self._prompt("Rename client", "New name:", initialvalue=current,
                           parent=self)
        if new is None:
            self._clear_status()
            return
        try:
            self.entries = roster.rename_client(self.entries, current, new)
        except roster.RosterError as exc:
            self._error(str(exc))
            return
        self._changed(f'✓ Renamed "{current}" → "{new.strip()}"')

    def do_remove(self) -> None:
        current = self.selected_name()
        if current is None:
            self._error("Select a client to remove.")
            return
        # A real modal, unlike the other actions: this destroys a name that
        # exists nowhere else.
        if not self._confirm("Remove client",
                             f'Remove "{current}" from the roster?', parent=self):
            self._clear_status()
            return
        self.entries = roster.remove_client(self.entries, current)
        self._changed(f'✓ Removed "{current}"')

    def do_save(self) -> None:
        if self._load_error is not None:
            # Writing now would overwrite the file load_roster() refused to
            # destroy with whatever this dialog was opened or rebuilt with.
            # The banner already shows this same text at rest (see
            # _clear_status), so an unprefixed repeat here would be the only
            # feedback a Save click produces and would look like nothing
            # happened — "Save refused" frames it as a response to the click.
            self._error(f"Save refused — {self._load_error}")
            return
        try:
            roster.save_roster(self.entries)
        except OSError as exc:
            # In a console=False build sys.stderr is None, so an unhandled
            # OSError here (OneDrive holding the file, antivirus, a roaming
            # profile) would vanish silently — no traceback lands anywhere a
            # user can see. Left `dirty`, so do_close() still asks before
            # discarding the unsaved edit rather than treating this as a
            # completed save. Not retried: the user can just click Save
            # again once whatever was holding the file lets go.
            self._error(f"Could not save — your changes were not written: {exc}")
            return
        self.dirty = False
        self._ok(f"✓ Saved — {len(self.entries)} clients")

    def do_close(self) -> None:
        if self.dirty and not self._confirm(
                "Discard changes",
                "You have unsaved changes. Discard them?", parent=self):
            return
        self.destroy()

    # --- selection ---------------------------------------------------------

    def selected_name(self) -> str | None:
        selection = self.listbox.curselection()
        return self.entries[selection[0]].name if selection else None

    def select(self, name: str) -> None:
        """Select by name — the handle the tests and keyboard users need."""
        for index, entry in enumerate(self.entries):
            if entry.name == name:
                self.listbox.selection_clear(0, "end")
                self.listbox.selection_set(index)
                return

    # --- internals ---------------------------------------------------------

    def _refresh(self) -> None:
        remembered = self.selected_name()
        self.listbox.delete(0, "end")
        for entry in self.entries:
            self.listbox.insert("end", entry.name)
        if remembered is not None:
            self.select(remembered)

    def _changed(self, message: str) -> None:
        self.dirty = True
        self._refresh()
        self._ok(message)

    def _ok(self, message: str) -> None:
        self.status_label.configure(style="Ok.TLabel")
        self.status_var.set(message)

    def _error(self, message: str) -> None:
        self.status_label.configure(style="Error.TLabel")
        self.status_var.set(message)

    def _clear_status(self) -> None:
        """A stale '✓ Saved' must never sit beneath edits that are not saved.

        Except when the roster failed to load: that message is the only
        on-screen explanation of why Save is locked, and a cancelled prompt
        or a declined Remove confirmation is not a reason to make it
        disappear. Restore it instead of blanking, so the explanation
        outlives every action that isn't itself a completed edit or a Save
        attempt (both of which set their own status via _ok/_error).
        """
        if self._load_error is not None:
            self._error(self._load_error)
        else:
            self.status_var.set("")
