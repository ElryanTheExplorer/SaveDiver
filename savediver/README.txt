SaveDiver - save editor for Dave the Diver
Linux / Steam Deck (Windows untested)
Source: https://github.com/ElryanTheExplorer/SaveDiver
Based on DaveSaveEd by FNGarvin (MIT license, see LICENSE):
https://github.com/FNGarvin/DaveSaveEd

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
