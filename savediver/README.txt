SaveDiver - save editor for Dave the Diver
Linux / Steam Deck (Windows untested)
Source: https://github.com/ElryanTheExplorer/SaveDiver
Based on DaveSaveEd by FNGarvin (MIT license, see LICENSE):
https://github.com/FNGarvin/DaveSaveEd

WHAT IT DOES
- Edit gold, bei, Artisan's Flame, followers and item counts
- Choose which fish you've caught and their stars
- Save browser: load a story-point save, or restore one of your backups
- Import and export whole saves
- Updates Steam's copy too, so Steam Cloud doesn't undo your edits
- Backs up your save before every change
- Follows your system's dark or light mode
- Steam Deck Game Mode: touch, controller and an on-screen number pad

HOW TO RUN
1. Extract the whole folder. Keep the files together.
2. Quit Dave the Diver.
3. Steam Deck / Linux: open a terminal in this folder and run
     python3 savediver/savediver.py
   Windows (UNTESTED): install Python 3 from python.org, then run
     python savediver\savediver.py

TO OPEN IT FROM THE START MENU AND STEAM (Steam Deck), run this once:
     python3 savediver/savediver.py --add-to-steam
   It then works in Game Mode with touch and the controller:
   D-pad/left stick moves, A selects, B goes back, X fish, Y save browser,
   LB/RB next section, Menu writes the save. Other Linux: --add-to-menu
   Run it again if you move the folder.

Pick a slot, make changes, then press "Write save".
STORY-POINT SAVES (press "Save browser...")
- Start of chapter 2
- Start of chapter 3
- After seahorse racing
- Start of chapter 5, Dredge ready
- Just before Godzilla
They don't have everything unlocked: gear, money and fish are roughly what
you'd have by then. No DLC is included or unlocked; you need to own it.
Loading one replaces the slot you picked once you press "Write save".

Every write first backs up the old save to .local/share/savediver/backups
in your home folder. Keep your own backup too.

UNTESTED: the story-point saves in-game; Windows on a real PC; fish
collection and Jungle item edits in-game; Game Mode on a real Steam Deck.

REQUIRES: Python 3 with tkinter (already on SteamOS).
Please report problems on the GitHub page above.

Designed and tested in-game by ElryanTheExplorer on a Steam Deck.
The code was mostly written with generative AI (Claude).
