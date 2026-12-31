"""Touch, keyboard and controller handling for SaveDiver's window.

Everything opens inside one window, because Steam's Game Mode shows one window at a time.
"""
import array
import os
import struct
import time

FOCUSABLE = ("TButton", "TEntry", "Treeview")


def game_mode():
    return bool(os.environ.get("GAMESCOPE_WAYLAND_DISPLAY"))


class Gamepad:
    """Reads controllers from Linux's /dev/input/js*. Does nothing elsewhere."""

    KEYS = {0x130: "a", 0x131: "b", 0x133: "x", 0x134: "y", 0x136: "lb", 0x137: "rb", 0x13b: "start"}
    AXES = {0: ("left", "right"), 1: ("up", "down"), 16: ("left", "right"), 17: ("up", "down"),
            4: ("scrollup", "scrolldown")}
    REPEATS = {"left", "right", "up", "down", "scrollup", "scrolldown"}

    def __init__(self, pattern="/dev/input/js{}"):
        self.pattern, self.pads, self.active, self.next_scan = pattern, {}, None, 0
        self.held = {}  # what's held down -> when it repeats next

    def scan(self):
        try:
            import fcntl
        except ImportError:  # Windows
            self.next_scan = float("inf")
            return
        self.next_scan = time.monotonic() + 2
        for i in range(8):
            path = self.pattern.format(i)
            if path in self.pads or not os.path.exists(path):
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            axes, keys = bytearray(64), bytearray(1024)
            try:
                fcntl.ioctl(fd, 0x80406a32, axes)  # which axis and button each number means
                fcntl.ioctl(fd, 0x84006a34, keys)
            except OSError:
                os.close(fd)
                continue
            self.pads[path] = (fd, axes, array.array("H", bytes(keys)), {})

    def read(self):
        """Names of the buttons and directions pressed since the last call."""
        now, out = time.monotonic(), []
        if now >= self.next_scan:
            self.scan()
        for path, (fd, axes, keys, _) in list(self.pads.items()):
            while True:
                try:
                    event = os.read(fd, 8)
                except BlockingIOError:
                    break
                except OSError:
                    event = b""
                if len(event) < 8:  # unplugged
                    os.close(fd)
                    del self.pads[path]
                    if self.active == path:
                        self.active = None
                        self.held.clear()
                    break
                self.handle(path, *struct.unpack("<IhBB", event)[1:], axes, keys, now, out)
        for name, due in self.held.items():
            if name[1] in self.REPEATS and now >= due:
                self.held[name] = now + 0.09
                out.append(name[1])
        return out

    def handle(self, path, value, kind, number, axes, keys, now, out):
        if kind & 0x80 or kind not in (1, 2):  # 0x80: the state when opened, not a press
            return
        down = value != 0 if kind == 1 else abs(value) > 16000
        if self.active is None and down:
            self.active = path  # Steam can show one controller twice; follow the first to act
        if path != self.active:
            return
        if kind == 1:
            name = self.KEYS.get(keys[number])
            if name and down:
                out.append(name)
            return
        names = self.AXES.get(axes[number])
        if not names:
            return
        name = names[value > 0] if down else None
        for other in names:
            if other != name:
                self.held.pop((number, other), None)
        if name and (number, name) not in self.held:
            self.held[number, name] = now + 0.4
            out.append(name)

    def release(self):
        self.held.clear()


class Screen:
    """Pages, focus and input for one Tk window."""

    def __init__(self, root, ttk, big, pad=None):
        self.root, self.ttk, self.big = root, ttk, big
        self.pages = []      # (frame, what B or Escape does, widget to return to)
        self.trees = {}      # list -> what A or a double tap does with a row
        self.on_pad = {}     # extra controller buttons on the main page
        self.on_back = None  # B on the main page
        self.pad = pad or Gamepad()
        root.bind_all("<<NextWindow>>", lambda e: self.step(1) or "break")
        root.bind_all("<<PrevWindow>>", lambda e: self.step(-1) or "break")
        for key in ("Up", "Down", "Left", "Right"):
            root.bind_all(f"<{key}>", lambda e, k=key.lower(): self.arrow_key(e, k))
        root.bind_class("TButton", "<Return>", lambda e: e.widget.invoke())
        root.bind_all("<Escape>", lambda e: self.back() if self.pages else None)
        self.poll()

    # --- Pages ---

    def open(self, back):
        page = self.ttk.Frame(self.root)
        page.place(relwidth=1, relheight=1)
        self.pages.append((page, back, self.focused()))
        return page

    def close(self, page):
        i = next(i for i, p in enumerate(self.pages) if p[0] is page)
        before = self.pages[i][2]
        del self.pages[i]
        page.destroy()
        for tree in [t for t in self.trees if not t.winfo_exists()]:
            del self.trees[tree]
        if before is not None and before.winfo_exists():
            before.focus_set()

    def back(self):
        if self.pages:
            self.pages[-1][1]()
        elif self.on_back:
            self.on_back()

    def ask(self, text, answers, cancel=None):
        """Show a question over everything and wait. answers: [(button text, value)]; the last is preselected."""
        done, result = self.wait_flag(), [cancel]

        def choose(value):
            result[0] = value
            done.set(1)

        page = self.open(lambda: choose(cancel))
        card = self.ttk.Frame(page, style="Card.TFrame", padding=24)
        card.place(relx=.5, rely=.5, anchor="center")
        self.root.update_idletasks()
        self.ttk.Label(card, text=text, style="Card.TLabel", justify="left",
                       wraplength=min(720, self.root.winfo_width() - 120)).pack(anchor="w")
        row = self.ttk.Frame(card, style="Row.TFrame")
        row.pack(anchor="e", pady=(20, 0))
        for label, value in answers:
            button = self.ttk.Button(row, text=label, command=lambda v=value: choose(v))
            button.pack(side="left", padx=(8, 0))
        button.focus_set()
        self.root.wait_variable(done)
        self.close(page)
        return result[0]

    def ask_number(self, title, value, top):
        """A number pad that also takes typing. Returns None if cancelled."""
        done, result, state = self.wait_flag(), [None], {"text": str(value), "fresh": True}

        def finish(ok):
            result[0] = int(state["text"] or 0) if ok else None
            done.set(1)

        def put(text):
            state.update(text=str(min(int(text or 0), top)) if text else "", fresh=False)
            number.configure(text=f"{int(state['text'] or 0):,}")

        def digit(d):
            put(d if state["fresh"] else state["text"] + d)

        page = self.open(lambda: finish(False))
        card = self.ttk.Frame(page, style="Card.TFrame", padding=20)
        card.place(relx=.5, rely=.5, anchor="center")
        self.ttk.Label(card, text=title, style="Card.TLabel").grid(columnspan=4, sticky="w")
        number = self.ttk.Label(card, style="Number.TLabel", anchor="e")
        number.grid(columnspan=4, sticky="ew", pady=(4, 0))
        self.ttk.Label(card, text=f"Up to {top:,}", style="Dim.TLabel").grid(columnspan=4, sticky="e", pady=(0, 10))
        number.configure(text=f"{value:,}")
        now = lambda: int(state["text"] or 0)
        keys = (("7", "8", "9", ("Max", lambda: put(str(top)))),
                ("4", "5", "6", ("+1", lambda: put(str(now() + 1)))),
                ("1", "2", "3", ("\u22121", lambda: put(str(max(0, now() - 1))))),
                (("Clear", lambda: put("")), "0", ("\u232b", lambda: put(state["text"][:-1])), ("+100", lambda: put(str(now() + 100)))),
                (None, None, ("Cancel", lambda: finish(False)), ("OK", lambda: finish(True))))
        for r, line in enumerate(keys, 3):
            for c, key in enumerate(line):
                if key is None:
                    continue
                label, cmd = key if isinstance(key, tuple) else (key, lambda d=key: digit(d))
                button = self.ttk.Button(card, text=label, command=cmd)
                button.grid(row=r, column=c, sticky="ew", padx=3, pady=3)
                button.bind("<Key>", lambda e: digit(e.char) if e.char and e.char in "0123456789" else None)
                button.bind("<BackSpace>", lambda e: put(state["text"][:-1]))
                if label == "OK":
                    button.focus_set()
        self.root.wait_variable(done)
        self.close(page)
        return result[0]

    def wait_flag(self):
        import tkinter
        return tkinter.IntVar(self.root)

    # --- Focus ---

    def focused(self):
        try:
            return self.root.focus_get()
        except KeyError:  # a menu or native dialog that Tk doesn't know by name
            return None

    def stops(self):
        """Everything that can take focus on the page in front, in reading order."""
        found, todo = [], [self.pages[-1][0] if self.pages else self.root]
        covers = [p[0] for p in self.pages[:-1]]
        while todo:
            w = todo.pop()
            if w in covers or not w.winfo_ismapped():
                continue
            if w.winfo_class() in FOCUSABLE and not w.instate(["disabled"]):
                found.append(w)
            todo += w.winfo_children()
        return sorted(found, key=lambda w: (w.winfo_rooty(), w.winfo_rootx()))

    def step(self, by):
        stops, now = self.stops(), self.focused()
        if stops:
            stops[(stops.index(now) + by) % len(stops) if now in stops else 0].focus_set()

    def move(self, way):
        """Focus the nearest thing in that direction."""
        stops, now = self.stops(), self.focused()
        if now not in stops:
            return self.step(1)
        box = lambda w: (w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(),
                         w.winfo_rooty() + w.winfo_height())
        x0, y0, x1, y1 = box(now)
        best = None
        for w in stops:
            a0, b0, a1, b1 = box(w)
            ahead = {"left": x0 - a1, "right": a0 - x1, "up": y0 - b1, "down": b0 - y1}[way]
            if w is now or ahead < -4:
                continue
            aside = (max(0, b0 - y1, y0 - b1), abs(b0 + b1 - y0 - y1) / 2) if way in ("left", "right") else \
                    (max(0, a0 - x1, x0 - a1), abs(a0 - x0))
            score = ahead + 3 * aside[0] + aside[1] / 10
            if best is None or score < best[0]:
                best = (score, w)
        if best:
            best[1].focus_set()

    # --- Lists ---

    def add_tree(self, tree, activate, tap=None):
        """Rows can be tapped, dragged to scroll, and opened with A, Enter or a double tap."""
        self.trees[tree] = activate
        press = {}

        def down(e):
            press.clear()
            if tree.identify_region(e.x, e.y) not in ("tree", "cell"):
                return None
            tree.focus_set()
            press.update(y=e.y, x=e.x, row=tree.identify_row(e.y), top=tree.yview()[0], drag=False)
            return "break"

        def drag(e):
            if not press:
                return None
            if abs(e.y - press["y"]) > (18 if self.big else 10):
                press["drag"] = True
            if press["drag"]:
                rows = len(self.rows(tree))
                height = int(self.ttk.Style(self.root).lookup("Treeview", "rowheight"))
                tree.yview_moveto(press["top"] + (press["y"] - e.y) / height / max(rows, 1))
            return "break"

        def up(e):
            if not press:
                return None
            row, dragged = press["row"], press["drag"]
            press.clear()
            if dragged or not row:
                return "break"
            now = time.monotonic()
            again = last.get("row") == row and now - last["at"] < 0.45
            last.update(row=None if again else row, at=now)
            if again and not tap:
                activate(row)
            elif tap:
                tap(row, bool(e.state & 1))
            else:
                self.select(tree, row)
                if tree.get_children(row):
                    tree.item(row, open=not tree.item(row, "open"))
            return "break"

        last = {}
        tree.bind("<ButtonPress-1>", down)
        tree.bind("<Double-Button-1>", down)
        tree.bind("<Triple-Button-1>", down)
        tree.bind("<B1-Motion>", drag)
        tree.bind("<ButtonRelease-1>", up)
        tree.bind("<Return>", lambda e: self.activate() or "break")
        tree.bind("<space>", lambda e: self.activate() or "break")
        for key in ("Up", "Down", "Left", "Right"):
            tree.bind(f"<{key}>", lambda e, k=key.lower(): self.go(k) or "break")

    @staticmethod
    def rows(tree, parent=""):
        out = []
        for row in tree.get_children(parent):
            out.append(row)
            if tree.item(row, "open"):
                out += Screen.rows(tree, row)
        return out

    @staticmethod
    def select(tree, row):
        tree.selection_set(row)
        tree.focus(row)
        tree.see(row)

    def move_row(self, tree, by):
        """Returns False at either end of the list."""
        rows = self.rows(tree)
        if not rows:
            return False
        now = next((r for r in (tree.focus(), *tree.selection()) if r in rows), None)
        if now is None:
            self.select(tree, rows[0])
            return True
        i = min(max(rows.index(now) + by, 0), len(rows) - 1)
        if rows[i] == now and now in tree.selection():
            return False
        self.select(tree, rows[i])
        return True

    # --- Input ---

    def arrow_key(self, event, way):
        if not isinstance(event.widget, str) and event.widget.winfo_class() == "TEntry" and way in ("left", "right"):
            return None  # moves the text cursor
        self.go(way)
        return "break"

    def go(self, way):
        now = self.focused()
        if now in self.trees:
            row = now.focus()
            if way in ("up", "down"):
                if self.move_row(now, -1 if way == "up" else 1):
                    return
            elif row and now.exists(row):
                if now.get_children(row) and bool(now.item(row, "open")) != (way == "right"):
                    now.item(row, open=way == "right")
                    return
                if way == "left" and now.parent(row):
                    return self.select(now, now.parent(row))
        self.move(way)

    def activate(self):
        now = self.focused()
        if now not in self.stops():
            return self.step(1)
        if now in self.trees:
            row = now.focus()
            if not row or not now.exists(row):
                return self.move_row(now, 1)
            self.trees[now](row)
        elif now.winfo_class() == "TButton":
            now.invoke()
        else:
            now.event_generate("<<Edit>>")

    def press(self, name):
        if name in ("up", "down", "left", "right"):
            self.go(name)
        elif name in ("scrollup", "scrolldown"):
            tree = self.focused()
            if tree not in self.trees:
                tree = next((w for w in reversed(self.stops()) if w in self.trees), None)
            if tree:
                tree.yview_scroll(-3 if name == "scrollup" else 3, "units")
        elif name == "a":
            self.activate()
        elif name == "b":
            self.back()
        elif name in ("lb", "rb"):
            self.step(-1 if name == "lb" else 1)
        elif not self.pages and name in self.on_pad:
            self.on_pad[name]()

    def poll(self):
        # Scheduled first: a press can open a question, which waits here until it's answered.
        self.root.after(16, self.poll)
        names = self.pad.read()
        if self.focused() is None:  # another window is in front, such as a game
            self.pad.release()
            return
        for name in names:
            self.press(name)
