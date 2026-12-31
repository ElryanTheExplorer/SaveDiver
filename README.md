# SaveDiver

A save editor for Dave the Diver that runs natively on Linux and Steam Deck. It needs only Python 3 with tkinter (already on SteamOS), so there is no Proton or build step.

![SaveDiver's main window](screenshots/1-main-window.png)

**Download:** [SaveDiver on Nexus Mods](https://www.nexusmods.com/davethediver/mods/93), or clone this repository:

```bash
git clone https://github.com/ElryanTheExplorer/SaveDiver.git
python3 SaveDiver/savediver/savediver.py
```

Based on [DaveSaveEd](https://github.com/FNGarvin/DaveSaveEd) by FNGarvin, which has a ready-made Windows program. See [Credits](#credits).

To open it from the start menu and from Steam (including Game Mode) on a Steam Deck, run this once:

```bash
python3 SaveDiver/savediver/savediver.py --add-to-steam
```

On other Linux systems, `--add-to-menu` adds just the start menu entry. Run it again if you move the folder.

Quit the game first, pick a slot, make changes, then press **Write save**.

| Save browser | Fish collection |
|---|---|
| ![Save browser with story points and backups](screenshots/2-save-browser.png) | ![Choosing fish and stars](screenshots/3-fish-stars.png) |

* **Edit:** gold, bei, Artisan's Flame, followers, and item counts.
* **Fish collection:** choose which fish are caught and with how many stars, by fish or by area, or copy the collection from another save.
* **Save browser:** load one of the included story-point saves, or restore one of your backups. It shows the in-game day, chapter, gold and fish caught for each.
* **Import and export:** paste a path or browse for a `.sav` or `.json` to load into a slot, or export a slot as JSON.
* **Steam Deck:** in Game Mode it opens full screen with large buttons, a number pad, and touch and controller support. Try it on the desktop with `--big`.

  | Control | Does |
  |---|---|
  | D-pad or left stick | Move |
  | Right stick | Scroll a list |
  | A / B | Select / back |
  | X / Y | Fish / save browser |
  | LB / RB | Previous / next section |
  | Menu | Write save |

  ![SaveDiver in Game Mode](screenshots/5-game-mode.png)

* **Install from the command line:** `savediver.py --install FILE [SLOT]`. With no slot it uses Manual 1 and Autosave 1, because Continue may open the autosave.
* **Steam Cloud:** the game keeps a second copy of each save in Steam's `userdata/<id>/1868140/remote` folder. With Steam Cloud on, it copies that one over the `SteamSData` file before loading, which undoes edits made only there. SaveDiver writes both copies.
* **Backups:** both copies are saved to `~/.local/share/savediver/backups` before every write.

| Part | Status |
|---|---|
| Importing or installing a whole save | Works in-game on a Steam Deck |
| Story-point saves | Checked against the game's data files, **not yet played in-game** |
| Fish collection window | Tested on copies of real saves, **not yet checked in-game** |
| Editing Jungle DLC items | Fixed DLC ID (14252301, where DaveSaveEd uses 14250001), **not yet checked in-game** |
| Steam Deck controller, touch and Game Mode | Tested with simulated input at 1280x800, **not yet on the real controls** |
| Windows | **Untested on a real PC.** Needs Python 3 installed |

Keep your own backup as well.

## Story-point saves

In [`story-saves`](story-saves), and under **Save browser...** in the editor:

1. Start of chapter 2
2. Start of chapter 3
3. After seahorse racing
4. Start of chapter 5, with the Dredge DLC ready to start
5. Just before the Godzilla DLC starts

They don't have everything unlocked: gear, money and fish are roughly what you'd have by then. They were built from an early save of my own and the game's data, not from anyone else's uploads. No DLC is included or unlocked, so you need to own it.

## Light and dark

SaveDiver follows your system's light or dark setting, and changes with it while open. If the system doesn't say, it's dark.

| Light | Dark |
|---|---|
| ![Main window, light](screenshots/1-main-window-light.png) | ![Main window, dark](screenshots/1-main-window.png) |
| ![Save browser, light](screenshots/2-save-browser-light.png) | ![Save browser, dark](screenshots/2-save-browser.png) |
| ![Fish window, light](screenshots/3-fish-stars-light.png) | ![Fish window, dark](screenshots/3-fish-stars.png) |

## Credits

* **FNGarvin**, author of DaveSaveEd. SaveDiver uses its item database (`embedded_sql.h`) and is a Python rewrite of its save decoding and ingredient tools. Used under the [MIT license](LICENSE).
* This repository is a fork, so the original C++ source is still here. Its documentation is in [DAVESAVEED-README.md](DAVESAVEED-README.md). For help with the original program, go to [its own page](https://github.com/FNGarvin/DaveSaveEd).
* Designed and tested in-game by ElryanTheExplorer on a Steam Deck. The code was mostly written with generative AI (Claude).
* Not affiliated with MINTROCKET or Nexon.
