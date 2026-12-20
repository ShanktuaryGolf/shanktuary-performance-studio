"""Settings UI for selecting the database used by the GSPro reader."""

import os
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from src.gspro import settings
from src.gspro.locate import locate_gspro_database_path
from src.gspro.poller import read_latest


def apply_database_choice(controller, active_for, override):
    """Validate the chosen file before changing a working reader."""
    current = settings.load_settings(refresh=True)
    source = current["source"]
    if source not in ("gspro", "both"):
        raise ValueError("Select GSPro as your shot source first.")
    if current["db_path_locked"]:
        raise ValueError("The database is set by SPS_GSPRO_DB.")
    override = os.path.abspath(override) if override else ""
    path = override or locate_gspro_database_path()
    # Check the resolved path as well, in case the selected file is a link.
    if any(
        tuple(part.casefold() for part in candidate.parts[-3:])
        == ("streamingassets", "defaultdatabase", "gspro.db")
        for candidate in (Path(path), Path(path).resolve())
    ):
        raise ValueError(
            "That is the GSPro installation template. Choose your user database "
            "(usually under AppData\\LocalLow\\GSPro\\GSPro)."
        )
    try:
        # Check the exact schema the poller reads, without requiring prior shots.
        read_latest(path, limit=0)
    except FileNotFoundError:
        raise ValueError("No database was found at this path. Browse for your GSPro.db.") from None
    except (OSError, sqlite3.Error, ValueError):
        raise ValueError("Studio could not read Driving Range shots from that file. "
                         "Choose your GSPro user database.") from None

    # Reopening and confirming the same path is not a new baseline.
    if override == current["db_path"] and active_for("gspro"):
        return
    controller.start(source, {"db_path": override})


def open_database_dialog(parent, controller, active_for):
    current = settings.load_settings()
    if current["source"] not in ("gspro", "both"):
        return
    automatic = locate_gspro_database_path()
    effective = current["db_path"] or automatic
    locked = current["db_path_locked"]

    dialog = tk.Toplevel(parent)
    dialog.title("GSPro database")
    dialog.transient(parent)
    dialog.minsize(390, 1)
    body = ttk.Frame(dialog, padding=16)
    body.pack(fill="both", expand=True)
    mode = "Environment override" if locked else "Custom file" if current["db_path"] else "Auto-detect"
    state = "configured" if active_for("gspro") else "configured · reader stopped"
    ttk.Label(body, text=f"Current database ({mode}; {state})").pack(anchor="w")
    path_entry = ttk.Entry(body, width=58)
    path_entry.insert(0, effective)
    path_entry.configure(state="readonly")
    path_entry.pack(fill="x", pady=(4, 10))
    note = tk.StringVar(value=(
        "This path is locked by SPS_GSPRO_DB." if locked else
        "Choose the GSPro user database on this PC. After switching, hit a new Driving Range shot."
    ))
    ttk.Label(body, textvariable=note, wraplength=360).pack(anchor="w")

    def apply(override):
        try:
            apply_database_choice(controller, active_for, override)
        except (ValueError, OSError, RuntimeError) as exc:
            note.set(str(exc))
        else:
            dialog.destroy()

    def browse():
        initial = Path(effective).parent
        path = filedialog.askopenfilename(
            parent=dialog, title="Choose your GSPro database",
            initialdir=str(initial) if initial.is_dir() else None,
            filetypes=[("SQLite databases", ("*.db", "*.sqlite", "*.sqlite3")),
                       ("All files", "*")],
        )
        if path:
            apply(path)

    buttons = ttk.Frame(body)
    buttons.pack(fill="x", pady=(14, 0))
    if not locked:
        ttk.Button(buttons, text="Browse…", command=browse).pack(side="left")
        ttk.Button(buttons, text="Use auto-detect", command=lambda: apply("")).pack(side="left", padx=8)
    close = ttk.Button(buttons, text="Close" if locked else "Cancel", command=dialog.destroy)
    close.pack(side="right")
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    dialog.update_idletasks()
    dialog.geometry(f"+{parent.winfo_rootx() + 30}+{parent.winfo_rooty() + 70}")
    dialog.grab_set()
    close.focus_set()
