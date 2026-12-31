SaveDiver - save editor for Dave the Diver
Linux / Steam Deck (Windows untested)
Source: https://github.com/ElryanTheExplorer/SaveDiver
Based on DaveSaveEd by FNGarvin (MIT license, see LICENSE):
https://github.com/FNGarvin/DaveSaveEd

WHAT IT DOES
- Edit gold, bei, Artisan's Flame, followers and item counts
- Choose which fish you've caught and their stars
- Import and export whole saves
- Updates Steam's copy too, so Steam Cloud doesn't undo your edits
- Backs up your save before every change

HOW TO RUN
1. Extract the whole folder. Keep the files together.
2. Quit Dave the Diver.
3. Steam Deck / Linux: open a terminal in this folder and run
     python3 savediver/savediver.py
   Windows (UNTESTED): install Python 3 from python.org, then run
     python savediver\savediver.py

Pick a slot, make changes, then press "Write save".
Every write first backs up the old save to .local/share/savediver/backups
in your home folder. Keep your own backup too.

UNTESTED: Windows on a real PC; fish collection and Jungle item edits in-game.

REQUIRES: Python 3 with tkinter (already on SteamOS).
Please report problems on the GitHub page above.

Designed and tested in-game by ElryanTheExplorer on a Steam Deck.
The code was mostly written with generative AI (Claude).
