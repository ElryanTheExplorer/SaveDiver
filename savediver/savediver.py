#!/usr/bin/env python3
"""SaveDiver: a save editor for Dave the Diver on Linux / Steam Deck (and Windows).

A Python version of DaveSaveEd by FNGarvin (MIT), https://github.com/FNGarvin/DaveSaveEd

Needs only Python 3 with tkinter. Item data comes from ../embedded_sql.h.

The game keeps each save twice: in its Proton prefix (SteamSData) and in Steam's
cloud folder (userdata/<id>/1868140/remote). With Steam Cloud on, it copies the
Steam one over the other before loading, so this editor always writes both.

  savediver.py          open the editor
  savediver.py --list   print the saves it can find
  savediver.py --install FILE [SLOT]
                         put a .sav or .json into a slot. With no slot, uses
                         Manual 1 and Autosave 1, so Continue opens it too
  savediver.py --big     full screen with large buttons, as in Game Mode
  savediver.py --add-to-menu    add SaveDiver to the start menu (Linux)
  savediver.py --add-to-steam   the same, and add it to Steam (SteamOS)
"""
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import zlib
from pathlib import Path
from urllib.parse import unquote, urlparse

from controls import Screen, game_mode

APP = "1868140"
KEY = b"GameData"
MAX_CURRENCY = 999_999_999
JUNGLE_DLC = 14252301  # upstream uses 14250001, but the game checks this one
DLC_IDS = {1: 14252001, 3: 14252201, 4: JUNGLE_DLC, 5: 14252401}
SAVE_RE = re.compile(r"^(m_|e_)?GameSave_\d+_GD\.sav$")
WINDOWS = os.name == "nt"
LOCAL_SAVES = "AppData/LocalLow/nexon/DAVE THE DIVER/SteamSData"
PREFIX_SAVES = "pfx/drive_c/users/steamuser/" + LOCAL_SAVES
BACKUPS = Path.home() / ".local/share/savediver/backups"
STORY_SAVES = Path(__file__).resolve().parent.parent / "story-saves"
DLC_NAMES = {14252001: "Dredge", 14252101: "Guilty Gear", 14252201: "Godzilla",
             14252301: "In the Jungle", 14252401: "Ichiban's Holiday"}

FIELDS = [
    ("Gold", ("PlayerInfo", "m_Gold"), MAX_CURRENCY),
    ("Bei", ("PlayerInfo", "m_Bei"), MAX_CURRENCY),
    ("Artisan's Flame", ("PlayerInfo", "m_ChefFlame"), 999_999),
    ("Followers", ("SNSInfo", "m_Follow_Count"), 99_999),
    ("Jungle Gold", ("JDLCContents", "junglePlayerInfoSave", "jungleGold"), MAX_CURRENCY),
    ("Jungle Flame", ("JDLCContents", "junglePlayerInfoSave", "jungleChefFlame"), 999_999),
]


class SaveError(Exception):
    pass


# --- Format: UTF-8 text, each UTF-16 unit XORed with a repeating key ---

def xor_text(text):
    units = bytearray(text.encode("utf-16-le", "surrogatepass"))
    for i in range(0, len(units), 2):
        units[i] ^= KEY[(i // 2) % len(KEY)]
    return units.decode("utf-16-le", "surrogatepass")


def encode(data):
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return xor_text(text).encode("utf-8")


def decode(raw):
    try:
        data = json.loads(xor_text(raw.decode("utf-8")))
    except ValueError as e:
        raise SaveError(f"Not a readable Dave the Diver save: {e}") from e
    if not isinstance(data, dict) or "PlayerInfo" not in data:
        raise SaveError("This file has no player data in it.")
    if encode(data) != raw:
        raise SaveError("This save would not survive a load and save unchanged, "
                        "so it is not safe to edit.")
    return data


def read_file(path):
    raw = path.read_bytes()
    if path.suffix.lower() != ".json":
        return decode(raw)
    data = json.loads(raw)
    if not isinstance(data, dict) or "PlayerInfo" not in data:
        raise SaveError("This file has no player data in it.")
    return data


# --- Finding and writing saves ---

def windows_steam_root():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            return Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam"


def steam_roots():
    if WINDOWS:
        root = windows_steam_root()
        if root.is_dir():
            yield root
        return
    seen = set()
    for p in (".local/share/Steam", ".steam/steam",
              ".var/app/com.valvesoftware.Steam/.local/share/Steam"):
        root = (Path.home() / p).resolve()
        if root.is_dir() and root not in seen:
            seen.add(root)
            yield root


def libraries(root):
    libs = [root]
    vdf = root / "steamapps/libraryfolders.vdf"
    if vdf.is_file():
        libs += map(Path, re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(errors="replace")))
    return list(dict.fromkeys(p.resolve() for p in libs))


def find_saves():
    """Return [(account, filename, [paths])], Steam's copy first, newest save first."""
    steam, game = [], []
    for root in steam_roots():
        steam += root.glob(f"userdata/*/{APP}/remote")
        if not WINDOWS:
            for lib in libraries(root):
                game += (lib / "steamapps/compatdata" / APP / PREFIX_SAVES).glob("*")
    if WINDOWS:
        game += (Path.home() / LOCAL_SAVES).glob("*")
    found = {}
    for d in steam + game:
        account = d.parent.parent.name if d.name == "remote" else d.name
        if account.isdigit() and d.is_dir():
            for f in d.iterdir():
                if SAVE_RE.match(f.name):
                    found.setdefault((account, f.name), []).append(f)
    saves = [(a, n, paths) for (a, n), paths in found.items()]
    return sorted(saves, key=lambda s: s[2][0].stat().st_mtime, reverse=True)


def clean_path(text):
    """Accept a pasted path: quoted, file:// link, ~, or with shell-escaped spaces."""
    text = text.strip().strip("\"'")
    if text.startswith("file://"):
        text = unquote(urlparse(text).path)
        if WINDOWS:
            text = text.lstrip("/")
    path = Path(text).expanduser()
    if not WINDOWS and not path.exists():
        path = Path(re.sub(r"\\(.)", r"\1", text)).expanduser()
    return path


def game_running():
    if WINDOWS:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq DaveTheDiver.exe"],
                             capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        return b"DaveTheDiver.exe" in out
    for p in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if b"DaveTheDiver.exe" in p.read_bytes():
                return True
        except OSError:
            pass
    return False


def write_save(paths, data):
    """Back up every copy, then replace every copy. Returns the backup folder."""
    if "LastUpdateTime" in data:  # .NET ticks; an imported save would otherwise look old
        age = datetime.datetime.now() - datetime.datetime(1, 1, 1)
        data["LastUpdateTime"] = age // datetime.timedelta(microseconds=1) * 10
    raw = encode(data)
    decode(raw)
    if game_running():
        raise SaveError("Dave the Diver is running. Quit the game first.")
    folder = BACKUPS / datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    for p in paths:
        dest = folder / ("steam" if p.parent.name == "remote" else "game")
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest / p.name)
    for p in paths:
        # Staged one level up so neither Steam nor the game sees a partial file.
        tmp = p.parent.parent / f".{p.name}.savediver"
        try:
            tmp.write_bytes(raw)
            shutil.copymode(p, tmp)
            os.replace(tmp, p)
        finally:
            tmp.unlink(missing_ok=True)
    return folder


# --- Editing ---

def load_items():
    text = (Path(__file__).resolve().parent.parent / "embedded_sql.h").read_text("utf-8")
    start = text.index("{", text.index("embedded_sql_compressed[]"))
    body = text[start:text.index("}", start)]
    blob = bytes(int(h, 16) for h in re.findall(r"0x([0-9a-fA-F]{2})", body))
    db = sqlite3.connect(":memory:")
    db.executescript(zlib.decompress(blob).decode("utf-8"))
    return db


def get_field(data, path):
    for key in path:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def set_field(data, path, value):
    get_field(data, path[:-1])[path[-1]] = value


def target_count(max_count):
    return next((t for m, t in ((9999, 6666), (999, 666), (99, 66)) if max_count >= m), 0)


def installed_dlcs(data):
    return set(get_field(data, ("GameInfo", "installedDLCs")) or [])


def items_in(data, db):
    """Yield (entry, count_key, group, name, max_count) for everything editable."""
    by_data_id, by_tid = {}, {}
    for tid, data_id, mx, name, image, cat in db.execute(
            "SELECT TID, ItemDataID, MaxCount, ItemTextID, ItemDetailImage, CategoryType FROM Items"):
        by_tid[tid] = (name, mx, image, cat)
        by_data_id.setdefault(data_id, (name, mx))
    for e in (data.get("Ingredients") or {}).values():
        if e.get("ingredientsID") in by_data_id:
            yield (e, "count", "Ingredient", *by_data_id[e["ingredientsID"]])
    for e in (data.get("InventoryItemSlot") or {}).values():
        name, mx, image, _ = by_tid.get(e.get("itemID"), (None, 0, "", ""))
        if name and image != "Unknown_PU" and e.get("totalCount", -1) >= 0:
            yield e, "totalCount", "Inventory", name, mx
    if JUNGLE_DLC in installed_dlcs(data):
        jungle = data.get("JDLCContents") or {}
        for e in (jungle.get("jungleIngredientsSave") or {}).values():
            if e.get("parentID") in by_tid:
                yield (e, "count", "Jungle ingredient", *by_tid[e["parentID"]][:2])
        for e in (jungle.get("JungleVilInven") or {}).values():
            name, mx, _, cat = by_tid.get(e.get("itemID"), (None, 0, "", ""))
            if name and cat != "Furniture" and "count" in e:
                yield e, "count", "Jungle inventory", name, mx


def max_owned(data, db):
    for entry, key, group, _, mx in items_in(data, db):
        if "ngredient" in group and target_count(mx):
            entry[key] = max(entry[key], target_count(mx))


def add_all(data, db):
    dlcs = installed_dlcs(data)
    jungle = (data.get("JDLCContents") or {}).get("jungleIngredientsSave")
    owned = {k: e["count"] for sec in (data["Ingredients"], jungle or {}) for k, e in sec.items()}
    times = {"lastGainTime": "04/01/2025 12:34:56", "lastGainGameTime": "10/03/2022 08:30:52"}
    for tid, parent, mx, dlc in db.execute(
            "SELECT I.TID, T.TID, T.MaxCount, T.DLCType FROM Ingredients I "
            "JOIN Items T ON I.TID = T.ItemDataID"):
        count, key = target_count(mx), str(tid)
        if not count or (dlc in DLC_IDS and DLC_IDS[dlc] not in dlcs):
            continue
        if tid > 99_999_999:
            if JUNGLE_DLC not in dlcs or jungle is None:
                continue
            section = jungle
            new = {"ingredientID": tid, "count": count, "isNew": True, "level": 1,
                   "parentID": parent, **times}
        else:
            section = data["Ingredients"]
            new = {"ingredientsID": tid, "parentID": parent, "count": count, "level": 1,
                   "branchCount": 0, "isNew": True, "placeTagMask": 1, **times}
        if key in section:
            # Some items have two rows; like the original, the last one wins.
            section[key]["count"] = max(owned.get(key, 0), count)
        else:
            section[key] = new


AREAS = {1: "Blue Hole Shallows", 2: "Blue Hole Medium Depth", 3: "Blue Hole Depths",
         9: "Blue Hole at Night", 6: "Seahorses", 7: "Glacial Passage", 4: "Glacial Area",
         5: "Hydrothermal Vents", 8: "Special"}


def load_fish():
    """Return {fish id: (area, name)} in Marinca card order."""
    text = Path(__file__).resolve().with_name("fish.json").read_text("utf-8")
    return {k: tuple(v) for k, v in json.loads(text).items()}


def fish_stars(data, fish_id):
    # The game stores up to 5 and shows anything from 3 up as three stars.
    return min(3, (get_field(data, ("CaughtFish", fish_id, "grade")) or 0))


def set_fish(data, fish, stars):
    """Set {fish id: 0-3 stars}; 0 removes the card. Unchanged fish are left alone."""
    stars = {k: n for k, n in stars.items() if n != fish_stars(data, k)}
    if not stars:
        return
    caught = data.setdefault("CaughtFish", {})
    for k, n in stars.items():
        if n:
            caught.setdefault(k, {"fishID": int(k), "grade": n, "isNew": False})["grade"] = n
        else:
            caught.pop(k, None)
    areas = {fish[k][0] for k in caught if k in fish}
    old = data.get("CaughtFishCategory") or []
    known = {a for a, _ in fish.values()}
    data["CaughtFishCategory"] = ([a for a in old if a in areas or a not in known]
                                  + sorted(areas - set(old)))


def describe(data):
    ticks = get_field(data, ("GameInfo", "todayDate")) or 0
    day = datetime.datetime(1, 1, 1) + datetime.timedelta(microseconds=ticks // 10)
    chapter = get_field(data, ("Chapter", "currentChapter"))
    return f"{day:%d %b %Y}", chapter, get_field(data, FIELDS[0][1])


def slot_label(name):
    kind = {"m_": "Manual", "e_": "Ending"}.get(name[:2], "Autosave")
    return f"{kind} {int(name.split('_')[-2]) + 1}"


# --- Save browser ---

def story_saves():
    """(path, title, description) of each save that comes with SaveDiver."""
    try:
        info = json.loads((STORY_SAVES / "info.json").read_text("utf-8"))
    except FileNotFoundError:
        return []
    return [(STORY_SAVES / name, title, text) for name, (title, text) in info.items()
            if (STORY_SAVES / name).is_file()]


def backups(limit=40):
    """(path, title, description) of the newest backups. Both copies hold the same save, so one is listed."""
    found = []
    for folder in sorted(BACKUPS.glob("*"), reverse=True):
        files = {p.name: p for kind in ("game", "steam") for p in sorted((folder / kind).glob("*.sav"))}
        for name, p in sorted(files.items()):
            try:
                when = datetime.datetime.strptime(folder.name[:15], "%Y%m%d_%H%M%S")
                label = slot_label(name)
            except (ValueError, IndexError):
                continue
            found.append((p, f"{label}, {when:%d %b %H:%M:%S}",
                          f"{label} as it was before SaveDiver changed it on {when:%d %b %Y at %H:%M:%S}."))
        if len(found) >= limit:
            break
    return found[:limit]


def save_details(data):
    stats = [f"{label}: {v:,}" for label, path, _ in FIELDS
             if (v := get_field(data, path)) and isinstance(v, int)]
    dlc = [DLC_NAMES[i] for i in sorted(installed_dlcs(data)) if i in DLC_NAMES]
    return "   ".join(stats) + f"\nDLC listed in the save: {', '.join(dlc) or 'none'}"


# --- Window ---

THEMES = {
    "dark": dict(bg="#1b2028", field="#12161c", button="#2b3340", hover="#3a4556", text="#e4e9f0",
                 dim="#97a3b1", edge="#39424f", select="#1f6f8b", ring="#5cc3e0"),
    "light": dict(bg="#eef1f5", field="#ffffff", button="#dde3ea", hover="#cbd4de", text="#1b2028",
                  dim="#5d6977", edge="#b4bfcb", select="#1f6f8b", ring="#1f6f8b"),
}


def system_theme():
    """"dark" or "light" as set in the system, or None if it doesn't say."""
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
        except OSError:
            return None
    try:
        out = subprocess.run(["dbus-send", "--session", "--print-reply=literal", "--reply-timeout=1000",
                              "--dest=org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                              "org.freedesktop.portal.Settings.Read",
                              "string:org.freedesktop.appearance", "string:color-scheme"],
                             capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"uint32 (\d)", out)  # 1 = dark, 2 = light, 0 = no preference
    return ("dark" if found[1] == "1" else "light") if found else None


def apply_theme(root, ttk, name, rowheight, big):
    c = THEMES[name]
    bg, button, text, edge, select = c["bg"], c["button"], c["text"], c["edge"], c["select"]
    root.configure(bg=bg)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=bg, foreground=text, fieldbackground=c["field"], bordercolor=edge,
                    lightcolor=edge, darkcolor=edge, troughcolor=c["field"], arrowcolor=text,
                    insertcolor=text, selectbackground=select, selectforeground="#ffffff", focuscolor=select)
    style.configure("TButton", background=button, padding=(12, 9) if big else 5)
    style.configure("TEntry", padding=8 if big else 1)
    style.configure("TScrollbar", background=button, arrowsize=26 if big else 14)
    style.configure("Card.TFrame", background=c["field"], bordercolor=edge, relief="solid", borderwidth=1)
    style.configure("Row.TFrame", background=c["field"])
    for label in ("Card", "Number", "Dim"):
        style.configure(f"{label}.TLabel", background=c["field"], foreground=c["dim"] if label == "Dim" else text)
    style.configure("Number.TLabel", font="SaveDiverNumber")
    style.configure("Hint.TLabel", foreground=c["dim"])
    style.configure("Treeview", background=c["field"], rowheight=rowheight)
    style.configure("Treeview.Heading", background=button, padding=4)
    for widget in ("TButton", "TScrollbar", "Treeview.Heading"):
        style.map(widget, background=[("disabled", bg), ("active", c["hover"])],
                  foreground=[("disabled", c["dim"])])
    # What has the focus must be obvious without a mouse
    style.map("TButton", background=[("disabled", bg), ("focus", select), ("active", c["hover"])],
              foreground=[("disabled", c["dim"]), ("focus", "#ffffff")], bordercolor=[("focus", c["ring"])])
    for widget in ("TEntry", "Treeview"):
        style.map(widget, bordercolor=[("focus", c["ring"])], lightcolor=[("focus", c["ring"])])
    style.map("Treeview", background=[("selected", select)], foreground=[("selected", "#ffffff")])


def kde_picker(mode, start, pattern, parent):
    """Ask with KDE's own file dialog. Returns a path, "" if cancelled, None if unavailable."""
    if not shutil.which("kdialog"):
        return None
    p = subprocess.run(["kdialog", "--title", "SaveDiver", "--attach", str(parent),
                        f"--get{mode}filename", str(start), pattern],
                       capture_output=True, text=True)
    if p.returncode == 0:
        return p.stdout.strip()
    return "" if p.returncode == 1 else None


def run_gui(big=False):
    import tkinter as tk
    from tkinter import filedialog, font, ttk

    db = load_items()
    root = tk.Tk()
    root.title("SaveDiver")
    big = big or game_mode()  # larger text and touch targets, full screen
    icon = tk.PhotoImage(file=Path(__file__).with_name("icon.png"))
    root.iconphoto(True, icon)
    base = font.nametofont("TkDefaultFont")
    if big:
        size = -max(20, root.winfo_screenheight() * 21 // 800)
        for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont"):
            font.nametofont(name).configure(size=size)
    number_font = font.Font(root, name="SaveDiverNumber", family=base.actual("family"),
                            size=base.cget("size") * 2, weight="bold")
    # Tk's fixed row height cuts letters off with larger system fonts.
    line = base.metrics("linespace")
    rowheight = line + (12 if big else 4)

    def follow_system(current=None):
        found = system_theme()
        name = found or current or "dark"
        if name != current:
            apply_theme(root, ttk, name, rowheight, big)
        if found:  # keep up if the system changes while SaveDiver is open
            root.after(3000, follow_system, name)

    follow_system()

    screen = Screen(root, ttk, big)
    screen.fonts = icon, number_font  # Tk drops these if nothing keeps them

    def confirm(text, yes):
        return screen.ask(text, [("Cancel", False), (yes, True)], cancel=False)

    state = {"saves": [], "paths": None, "data": None, "rows": {}, "dirty": False}
    local = Path(__file__).resolve().parent.parent / "Saves"
    state["folder"] = local if local.is_dir() else Path.home()

    def guarded(fn):
        def call(*_):
            try:
                fn()
            except (SaveError, OSError, ValueError) as e:
                screen.ask(str(e), [("OK", None)])
        return call

    slots = ttk.Treeview(root, columns=("saved", "day", "chapter", "gold"), height=4 if big else 5)
    for col, text, width in (("#0", "Slot", 210), ("saved", "Saved", 150),
                             ("day", "In-game day", 120), ("chapter", "Chapter", 70),
                             ("gold", "Gold", 110)):
        slots.heading(col, text=text)
        slots.column(col, width=width)
    slots.pack(fill="x", padx=8, pady=8)

    form = ttk.Frame(root)
    form.pack(fill="x", padx=8)
    values = {}
    for i, (label, path, cap) in enumerate(FIELDS):
        r, c = divmod(i, 2)
        ttk.Label(form, text=label).grid(row=r, column=c * 3, sticky="w", padx=4, pady=3)
        var = values[path] = tk.StringVar()
        box = ttk.Entry(form, textvariable=var, width=16)
        box.grid(row=r, column=c * 3 + 1)
        box.bind("<<Edit>>", lambda e, a=(label, path, cap): edit_field(*a))
        if big:  # no keyboard, so a tap opens the number pad
            box.bind("<Button-1>", lambda e, a=(label, path, cap): root.after_idle(edit_field, *a))
        ttk.Button(form, text="Max", command=lambda v=var, m=cap: v.set(str(m))
                   ).grid(row=r, column=c * 3 + 2, padx=(2, 24))

    pathbar = ttk.Frame(root)
    if not big:  # file dialogs and typed paths are for the desktop
        pathbar.pack(fill="x", padx=8, pady=(8, 0))
    ttk.Label(pathbar, text="Import from path").pack(side="left", padx=4)
    path_text = tk.StringVar()
    path_box = ttk.Entry(pathbar, textvariable=path_text)
    path_box.pack(side="left", fill="x", expand=True)

    bar = ttk.Frame(root)
    bar.pack(side="bottom", fill="x", padx=8, pady=8)
    status = tk.StringVar(value="Pick a save above.")
    if big:
        ttk.Label(root, style="Hint.TLabel", text="A  select     B  back     X  fish     Y  save browser     "
                  "LB / RB  next section     Menu  write save").pack(side="bottom", padx=8, pady=(0, 8))
        bar.pack_configure(pady=(8, 4))
    ttk.Label(root, textvariable=status, wraplength=root.winfo_screenwidth() - 40 if big else 930
              ).pack(side="bottom", fill="x", padx=8)
    body = ttk.Frame(root)
    body.pack(fill="both", expand=True, padx=8, pady=8)
    items = ttk.Treeview(body, columns=("group", "count", "max"))
    scroll = ttk.Scrollbar(body, command=items.yview)
    items.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    for col, text, width in (("#0", "Item", 330),
                             ("group", "Type", 150), ("count", "Count", 80), ("max", "Max", 80)):
        items.heading(col, text=text)
        items.column(col, width=width)
    items.pack(fill="both", expand=True)

    def show():
        for path, var in values.items():
            v = get_field(state["data"], path)
            var.set("" if v is None else str(v))
        items.delete(*items.get_children())
        state["rows"] = {}
        for e, key, group, name, mx in sorted(items_in(state["data"], db), key=lambda r: r[2:4]):
            row = items.insert("", "end", text=name.replace("_", " "), values=(group, e[key], mx))
            state["rows"][row] = (e, key, name, mx)

    def edit_field(label, path, cap):
        if state["data"] is None or get_field(state["data"], path) is None:
            return
        text = values[path].get().strip().replace(",", "")
        n = screen.ask_number(label, int(text) if text.isdecimal() else 0, cap)
        if n is not None:
            values[path].set(str(n))

    def commit_fields():
        if state["data"] is None:
            raise SaveError("Pick a save first.")
        parsed = {}
        for label, path, cap in FIELDS:
            text = values[path].get().strip().replace(",", "")
            old = get_field(state["data"], path)
            if old is None or text == str(old):
                continue
            try:
                parsed[path] = int(text)
            except ValueError:
                raise SaveError(f"{label} must be a whole number.") from None
            if not 0 <= parsed[path] <= cap:
                raise SaveError(f"{label} must be between 0 and {cap:,}.")
        for path, v in parsed.items():
            set_field(state["data"], path, v)
        state["dirty"] |= bool(parsed)

    def refresh():
        state.update(paths=None, data=None, rows={}, dirty=False)
        items.delete(*items.get_children())
        slots.delete(*slots.get_children())
        for var in values.values():
            var.set("")
        state["saves"] = find_saves()
        for i, (_, name, paths) in enumerate(state["saves"]):
            when = datetime.datetime.fromtimestamp(paths[0].stat().st_mtime)
            try:
                info = describe(decode(paths[0].read_bytes()))
            except (SaveError, OSError):
                info = ("unreadable", "", "")
            slots.insert("", "end", iid=str(i), text=slot_label(name),
                         values=(f"{when:%d %b %H:%M:%S}", *info))
        if not state["saves"]:
            status.set("No saves found.")

    def pick():
        if not slots.selection():
            return
        _, name, paths = state["saves"][int(slots.selection()[0])]
        if paths == state["paths"]:
            return
        if state["dirty"] and not confirm("Discard unsaved changes?", "Discard"):
            old = [s[2] for s in state["saves"]].index(state["paths"])
            screen.select(slots, str(old))
            return
        data = decode(paths[0].read_bytes())
        state.update(paths=paths, data=data, dirty=False)
        show()
        status.set(f"Loaded {name} ({len(paths)} "
                   f"{'copies' if len(paths) > 1 else 'copy'} will be updated).")

    def edit_item(row=None):
        row = row or next(iter(items.selection()), None)
        if row not in state["rows"]:
            raise SaveError("Pick an item in the list first.")
        entry, key, name, mx = state["rows"][row]
        n = screen.ask_number(name.replace("_", " "), entry[key], max(mx, entry[key]))
        if n is not None:
            entry[key] = n
            state["dirty"] = True
            items.set(row, "count", n)
            status.set("Changed in the editor. Not written yet.")

    def bulk(fn):
        def go():
            commit_fields()
            fn(state["data"], db)
            state["dirty"] = True
            show()
            status.set("Changed in the editor. Not written yet.")
        return guarded(go)

    def edit_fish():
        commit_fields()
        fish, data = load_fish(), state["data"]
        stars = {k: fish_stars(data, k) for k in fish}
        win = screen.open(lambda: leave())
        ttk.Label(win, text="Pick fish, or an area for everything in it. Then choose stars.").pack(
            anchor="w", padx=8, pady=6)
        foot = ttk.Frame(win)
        foot.pack(side="bottom", fill="x", padx=8, pady=8)
        body = ttk.Frame(win)
        body.pack(fill="both", expand=True, padx=8)
        tree = ttk.Treeview(body, columns=("stars",), selectmode="extended")
        scroll = ttk.Scrollbar(body, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True)
        tree.heading("#0", text="Fish")
        tree.heading("stars", text="Caught")
        tree.column("stars", width=110, stretch=False)
        for area, title in AREAS.items():
            tree.insert("", "end", iid=f"area{area}", text=title)
        for k, (area, name) in fish.items():
            tree.insert(f"area{area}", "end", iid=k, text=name)

        def redraw():
            for k, n in stars.items():
                tree.set(k, "stars", "\u2605" * n or "-")
            for area in AREAS:
                kids = tree.get_children(f"area{area}")
                tree.set(f"area{area}", "stars", f"{sum(stars[k] > 0 for k in kids)} / {len(kids)}")

        def choose(n):
            for row in tree.selection():
                for k in tree.get_children(row) or [row]:
                    stars[k] = n
            redraw()

        def tap(row, shift):
            """Tapping fish picks several. Tapping an area picks all of it and opens it."""
            if tree.get_children(row):
                on = row in tree.selection()
                tree.item(row, open=not on or not tree.item(row, "open"))
                tree.selection_set(() if on else row)
            else:
                rows = screen.rows(tree)
                if shift and tree.focus() in rows:
                    a, b = sorted((rows.index(tree.focus()), rows.index(row)))
                    tree.selection_add([k for k in rows[a:b + 1] if k in fish])
                else:
                    tree.selection_toggle(row)
                tree.selection_remove([k for k in tree.selection() if k not in fish])
            tree.focus(row)

        def activate(row):
            """A steps one fish through its stars, or opens an area."""
            if row in fish:
                stars[row] = (stars[row] + 1) % 4
                redraw()
            else:
                tree.item(row, open=not tree.item(row, "open"))

        def leave():
            if any(n != fish_stars(data, k) for k, n in stars.items()) and not confirm(
                    "Leave without keeping your fish changes?", "Leave"):
                return
            screen.close(win)

        def copy_from():
            name = kde_picker("open", state["folder"], "*.sav *.json|Saves", root.winfo_id())
            if name is None:
                name = filedialog.askopenfilename(initialdir=state["folder"],
                                                  filetypes=[("Saves", "*.sav *.json")])
            if name:
                other = read_file(Path(name))
                stars.update({k: fish_stars(other, k) for k in fish})
                redraw()

        def done():
            if any(n != fish_stars(data, k) for k, n in stars.items()):
                set_fish(data, fish, stars)
                state["dirty"] = True
                status.set("Fish changed in the editor. Not written yet.")
            screen.close(win)

        for n, text in enumerate(("Not caught", "\u2605", "\u2605\u2605", "\u2605\u2605\u2605")):
            ttk.Button(foot, text=text, command=lambda n=n: choose(n)).pack(side="left", padx=1)
        ttk.Button(foot, text="OK", command=done).pack(side="right")
        ttk.Button(foot, text="Cancel", command=leave).pack(side="right", padx=4)
        if not big:
            ttk.Button(foot, text="Copy from save...", command=guarded(copy_from)).pack(side="right")
        redraw()
        screen.add_tree(tree, activate, tap)
        tree.focus_set()
        screen.move_row(tree, 0)

    def browse_saves():
        win = screen.open(lambda: screen.close(win))
        foot = ttk.Frame(win)
        foot.pack(side="bottom", fill="x", padx=8, pady=8)
        about = tk.StringVar(value="Pick a save to see what's in it.")
        # A fixed height, so the list doesn't jump as the text changes
        info = ttk.Frame(win, height=line * 5)
        info.pack(side="bottom", fill="x", padx=12, pady=4)
        info.pack_propagate(False)
        ttk.Label(info, textvariable=about, wraplength=900, justify="left").pack(anchor="nw")
        body = ttk.Frame(win)
        body.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        tree = ttk.Treeview(body, columns=("day", "chapter", "gold", "fish"), selectmode="browse")
        scroll = ttk.Scrollbar(body, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True)
        for col, text, width in (("#0", "Save", 330), ("day", "In-game day", 130),
                                 ("chapter", "Chapter", 100), ("gold", "Gold", 110), ("fish", "Fish", 90)):
            tree.heading(col, text=text)
            tree.column(col, width=width)
        fish, found = load_fish(), {}
        for group, title, saves in (("story", "Story points", story_saves()),
                                    ("backups", "Your backups", backups())):
            tree.insert("", "end", iid=group, text=f"{title} ({len(saves)})", open=True)
            for i, (path, name, text) in enumerate(saves):
                try:
                    data = read_file(path)
                    caught = sum(fish_stars(data, k) > 0 for k in fish)
                    row = (*describe(data), f"{caught} / {len(fish)}")
                except (SaveError, OSError, ValueError):
                    continue
                found[f"{group}{i}"] = (path, name, f"{text}\n\n{save_details(data)}")
                tree.insert(group, "end", iid=f"{group}{i}", text=name, values=row)

        def chosen():
            return found.get((tree.selection() or ("",))[0])

        def show_about(*_):
            save = chosen()
            about.set(save[2] if save else "Pick a save to see what's in it.")
            load.state(["!disabled" if save and state["paths"] else "disabled"])

        def load_save(*_):
            save = chosen()
            if not save or not state["paths"]:
                return
            if state["dirty"] and not confirm("Discard unsaved changes?", "Discard"):
                return
            state.update(data=read_file(save[0]), dirty=True)
            show()
            status.set(f"Loaded \u201c{save[1]}\u201d into {slot}. Not written yet.")
            screen.close(win)

        slot = next((slot_label(s[1]) for s in state["saves"] if s[2] == state["paths"]), None)
        load = ttk.Button(foot, text=f"Load into {slot}" if slot else "Pick a slot in the main window first",
                          command=guarded(load_save))
        load.pack(side="right")
        ttk.Button(foot, text="Close", command=lambda: screen.close(win)).pack(side="right", padx=4)
        tree.bind("<<TreeviewSelect>>", show_about)
        screen.add_tree(tree, lambda row: guarded(load_save)() if row in found
                        else tree.item(row, open=not tree.item(row, "open")))
        show_about()
        tree.focus_set()
        screen.move_row(tree, 0)

    def import_path(path):
        commit_fields()
        if path.is_dir():
            state["folder"] = path
            return browse()
        if not path.is_file():
            raise SaveError(f"No file at {path}")
        data = read_file(path)
        state.update(data=data, dirty=True, folder=path.parent)
        show()
        status.set(f"Imported {path.name} into this slot. Not written yet.")

    def import_pasted():
        if path_text.get().strip():
            import_path(clean_path(path_text.get()))

    def browse():
        commit_fields()
        name = kde_picker("open", state["folder"], "*.sav *.json|Saves", root.winfo_id())
        if name is None:
            name = filedialog.askopenfilename(initialdir=state["folder"],
                                              filetypes=[("Saves", "*.sav *.json")])
        if name:
            path_text.set(name)
            import_path(Path(name))

    def export_file():
        commit_fields()
        name = kde_picker("save", state["folder"] / "save.json", "*.json|JSON", root.winfo_id())
        if name is None:
            name = filedialog.asksaveasfilename(defaultextension=".json", initialfile="save.json",
                                                initialdir=state["folder"])
        if name:
            state["folder"] = Path(name).parent
            Path(name).write_text(json.dumps(state["data"], indent=2, ensure_ascii=False), "utf-8")

    def write():
        commit_fields()
        paths, note = state["paths"], ""
        account, name = next(s[:2] for s in state["saves"] if s[2] == paths)
        auto = slot_paths(state["saves"], account, CONTINUE_SLOT)
        if auto and slot_label(name) != CONTINUE_SLOT:
            answer = screen.ask(
                f"Continue on the title screen may open {CONTINUE_SLOT}, not {slot_label(name)}.\n\n"
                f"Replace {CONTINUE_SLOT} with this save too? The old one is backed up.",
                [("Cancel", None), (f"Only {slot_label(name)}", False), ("Replace both", True)])
            if answer is None:
                return
            if answer:
                paths = paths + auto
            else:
                note = f"Load {slot_label(name)} from the menu, not Continue. "
        folder = write_save(paths, state["data"])
        refresh()
        status.set(f"Saved. {note}Backup: {folder}")

    def close(always_ask=False):
        if screen.pages:  # closing the window backs out of a question first
            return screen.back()
        try:
            commit_fields()
        except SaveError:
            pass
        if state["dirty"]:
            leave = confirm("Quit without saving?", "Quit")
        else:
            leave = not always_ask or confirm("Quit SaveDiver?", "Quit")
        if leave:
            root.destroy()

    for text, cmd in (("Change count...", guarded(edit_item)),
                      ("Max owned ingredients", bulk(max_owned)),
                      ("Add all ingredients", bulk(add_all)),
                      ("Fish...", guarded(edit_fish)),
                      ("Save browser...", guarded(browse_saves))):
        ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=2)
    ttk.Button(bar, text="Write save", command=guarded(write)).pack(side="right")
    ttk.Button(pathbar, text="Import", command=guarded(import_pasted)).pack(side="left", padx=2)
    ttk.Button(pathbar, text="Browse...", command=guarded(browse)).pack(side="left")
    ttk.Button(pathbar, text="Export JSON...", command=guarded(export_file)).pack(side="left", padx=(2, 0))
    path_box.bind("<Return>", guarded(import_pasted))
    slots.bind("<<TreeviewSelect>>", guarded(pick))
    screen.add_tree(slots, lambda row: items.focus_set())
    screen.add_tree(items, lambda row: guarded(lambda: edit_item(row))())
    screen.on_pad = {"x": guarded(edit_fish), "y": guarded(browse_saves), "start": guarded(write)}
    screen.on_back = lambda: root.after_idle(close, True)
    root.protocol("WM_DELETE_WINDOW", close)
    if big:
        root.geometry(f"{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0")
        root.attributes("-fullscreen", True)
    else:  # wider if the text needs it, but never bigger than the screen
        root.update_idletasks()
        root.geometry(f"{min(max(860, root.winfo_reqwidth()), root.winfo_screenwidth())}"
                      f"x{min(740, root.winfo_screenheight() - 60)}")
    refresh()
    slots.focus_set()
    return root


CONTINUE_SLOT = "Autosave 1"


def slot_paths(saves, account, slot):
    return next((p for a, n, p in saves if a == account and slot_label(n) == slot), None)


def install(file, slot=None):
    data = read_file(clean_path(file))
    saves = find_saves()
    slots = [slot.capitalize()] if slot else ["Manual 1", CONTINUE_SLOT]
    accounts = {a for a, n, _ in saves if slot_label(n) in slots}
    if len(accounts) != 1:
        raise SaveError(f"Found {len(accounts)} accounts with {' or '.join(slots)}; need one. Try --list.")
    account = accounts.pop()
    targets = [(s, slot_paths(saves, account, s)) for s in slots]
    folder = write_save([p for _, paths in targets for p in paths or []], data)
    day, chapter, gold = describe(data)
    print(f"{' and '.join(s for s, p in targets if p)}: day {day}, chapter {chapter}, gold {gold}")
    if CONTINUE_SLOT not in slots:
        print(f"Load {slots[0]} from the menu. Continue may open {CONTINUE_SLOT} instead.")
    print(f"Backup: {folder}")


# --- Start menu and Steam ---

def add_to_menu():
    """Write a start menu entry for this copy of SaveDiver. Returns its path."""
    here = Path(__file__).resolve()
    if WINDOWS:
        raise SaveError("This only works on Linux.")
    if any(c in str(here) for c in '"`$\\%\n'):
        raise SaveError(f"Move SaveDiver to a folder with a simpler name first: {here.parent}")
    entry = Path.home() / ".local/share/applications/savediver.desktop"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text("[Desktop Entry]\nType=Application\nName=SaveDiver\n"
                     "Comment=Save editor for Dave the Diver\n"
                     f'Exec=/usr/bin/env python3 "{here}"\n'
                     f"Icon={here.parent / 'icon.png'}\n"
                     "Terminal=false\nCategories=Game;\n", "utf-8")
    entry.chmod(0o755)
    return entry


def in_steam():
    return any(b"SaveDiver\0" in f.read_bytes() for root in steam_roots()
               for f in root.glob("userdata/*/config/shortcuts.vdf"))


def add_to_steam():
    entry = add_to_menu()
    print(f"Added to the start menu: {entry}")
    if in_steam():
        print("SaveDiver is already in Steam.")
    elif not shutil.which("steamos-add-to-steam"):
        raise SaveError("This isn't SteamOS. In Steam, use Games > Add a Non-Steam Game and pick SaveDiver.")
    else:
        subprocess.run(["steamos-add-to-steam", str(entry)], check=True, timeout=30)
        print("Added to Steam, under Non-Steam.")


def main():
    if sys.argv[1:] == ["--list"]:
        for account, name, paths in find_saves():
            day, chapter, gold = describe(decode(paths[0].read_bytes()))
            print(f"{slot_label(name):12} day {day}  chapter {chapter}  gold {gold}")
            for p in paths:
                print("   ", p)
    elif sys.argv[1:2] == ["--install"] and len(sys.argv) in (3, 4):
        try:
            install(*sys.argv[2:])
        except (SaveError, OSError, ValueError) as e:
            sys.exit(f"Not installed: {e}")
    elif sys.argv[1:] in (["--add-to-menu"], ["--add-to-steam"]):
        try:
            if sys.argv[1] == "--add-to-steam":
                add_to_steam()
            else:
                print(f"Added to the start menu: {add_to_menu()}")
        except (SaveError, OSError, subprocess.SubprocessError) as e:
            sys.exit(str(e))
    elif sys.argv[1:] == ["--big"]:
        run_gui(big=True).mainloop()
    elif len(sys.argv) > 1:
        print(__doc__)
    else:
        run_gui().mainloop()


if __name__ == "__main__":
    main()
