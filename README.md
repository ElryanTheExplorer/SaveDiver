# SaveDiver

A save editor for Dave the Diver that runs natively on Linux and Steam Deck. It needs only Python 3 with tkinter (already on SteamOS), so there is no Proton or build step.

Based on [DaveSaveEd](https://github.com/FNGarvin/DaveSaveEd) by FNGarvin, which has a ready-made Windows program. See [Credits](#credits).

```bash
git clone https://github.com/ElryanTheExplorer/SaveDiver.git
python3 SaveDiver/savediver/savediver.py
```

Quit the game first, pick a slot, make changes, then press **Write save**.

* **Edit:** gold, bei, Artisan's Flame, followers, and item counts.
* **Fish collection:** choose which fish are caught and with how many stars, by fish or by area, or copy the collection from another save.
* **Import and export:** paste a path or browse for a `.sav` or `.json` to load into a slot, or export a slot as JSON.
* **Install from the command line:** `savediver.py --install FILE [SLOT]`. With no slot it uses Manual 1 and Autosave 1, because Continue may open the autosave.
* **Steam Cloud:** the game keeps a second copy of each save in Steam's `userdata/<id>/1868140/remote` folder. With Steam Cloud on, it copies that one over the `SteamSData` file before loading, which undoes edits made only there. SaveDiver writes both copies.
* **Backups:** both copies are saved to `~/.local/share/savediver/backups` before every write.

| Part | Status |
|---|---|
| Importing or installing a whole save | Works in-game on a Steam Deck |
| Fish collection window | Tested on copies of real saves, **not yet checked in-game** |
| Editing Jungle DLC items | Fixed DLC ID (14252301, where DaveSaveEd uses 14250001), **not yet checked in-game** |
| Windows | **Untested on a real PC.** Needs Python 3 installed |

Keep your own backup as well.

## Credits

* **FNGarvin**, author of DaveSaveEd. SaveDiver uses its item database (`embedded_sql.h`) and is a Python rewrite of its save decoding and ingredient tools. Used under the [MIT license](LICENSE).
* This repository is a fork, so the original C++ source is still here. Its documentation is in [DAVESAVEED-README.md](DAVESAVEED-README.md). For help with the original program, go to [its own page](https://github.com/FNGarvin/DaveSaveEd).
* Designed and tested in-game by ElryanTheExplorer on a Steam Deck. The code was mostly written with generative AI (Claude).
* Not affiliated with MINTROCKET or Nexon.
