# On-device test: Snake on Batocera (Raspberry Pi)

Follow these steps on the Pi with the TV and a controller. Write the result
next to each step (pass / fail and anything odd), then send back the filled-in
list together with:

- the output of step 1 (`--info`), and
- `/userdata/saves/pygame/snake/snake.log` after step 6, and again after
  step 13.

Nothing here can damage Batocera. The game only writes to
`/userdata/roms/pygame/snake/` (when you copy it) and
`/userdata/saves/pygame/snake/`.

**Before you start.** Install the game as described in `README.md`
(build, copy to `/userdata/roms/pygame/snake/`, Update gamelists). Have a
computer that can SSH into the Pi (`ssh root@batocera.local`, password `linux`).

| # | Step | Pass if | Result |
|---|---|---|---|
| 1 | Over SSH: `python /userdata/roms/pygame/snake/snake.pygame --info` | It prints Python and pygame versions, "SDL GameController support available", your controller as "recognised by SDL", an Audio line, "Files all present", and a Leaderboard line (note whether it says "SQLite database" or "JSON file"; both work). | |
| 2 | Note your Batocera version (Main menu → System settings, or `batocera-version` over SSH) and your Pi model (4 or 5). | — | |
| 3 | In EmulationStation, open the **Pygame** system. | Snake is listed, as a game or inside a `snake` folder (note which). | |
| 4 | Launch Snake. | The start screen fills the TV with no black borders, nothing is cut off at the edges, and text is sharp. | |
| 5 | Use only the controller (no keyboard plugged in). Move through the menu with the D-pad, then the stick; toggle Music; start a game with A. | Each press moves the focus exactly one item (not two). The music toggle changes the label. | |
| 6 | Play for about 2 minutes: steer with the D-pad and the stick, eat some food, pause with Start, resume with Start, open the pause menu and choose Restart. | Steering feels immediate; no turn is missed or doubled; Start pauses and resumes; B during play does **not** pause. | |
| 7 | Listen during step 6. | Music plays and the turn, eat and menu sounds are audible over the TV. | |
| 8 | Die on purpose (turn into your own body). | The head blinks, then the red game-over screen appears. A "game over" sound plays (and a "new best" sound on a new best). | |
| 8a | After the game over, on **Who played?**, choose **+ New player** and enter a name with the controller only (D-pad, A to type, B to delete, Start to finish). Play again, score something, and choose your name from the list. Then open **Main menu → Leaderboard**. | The keyboard is easy to use from the sofa; your name appears once on the leaderboard with your best score and 2 games. | |
| 8b | On the Leaderboard screen, hold **L and R** together for 2 seconds. In the secret menu, rename your player, then rename it back; then add a throwaway player (play a short game) and **Remove** it. | The secret menu opens only after the 2-second hold; renaming keeps the best score; Remove asks first and the player is gone from the leaderboard afterwards (also after relaunching). | |
| 9 | During a game, unplug the controller (or switch it off). Plug it back in. | The game pauses with "Controller disconnected"; after reconnecting it says "Controller connected" and stays paused until you press Start. | |
| 10 | Press **Hotkey+Start**. | You're back in EmulationStation within a second or two. | |
| 11 | Launch Snake again. | The start screen shows your best score from before. | |
| 12 | From the main menu choose **Exit to Batocera**. Launch again and hold **Select+Start** for half a second. | Both return to EmulationStation. | |
| 13 | Set up a speed check: create `/userdata/saves/pygame/snake/settings.json` containing `{"perf_log": true}` (keep any other keys already in it). Play for 2 minutes, then exit. | In `snake.log`, the `Perf` lines show about 60 loops/s and few "late" frames, and the game felt smooth. | |
| 14 | Only if step 13 felt slow: add `"render_height": 720` to `settings.json` and repeat step 13. | Smoother than at 1080. | |
| 15 | Reboot the Pi. Launch Snake. | The best score, Music setting and leaderboard are kept. | |
| 16 | Copy `dist/snake` to the Pi again (overwrite), Update gamelists, launch. | The best score and settings are still there. | |
| 17 | Optional: add the `gamelist.xml` entry from the README. | The game shows its picture and description. | |

## What the log should contain

Near the top of `snake.log`:

```
INFO Python 3.x.x, pygame 2.6.1, SDL 2.x.x
INFO Display: scaled fullscreen + vsync, window (1920, 1080), logical (1920, 1080), driver KMSDRM
INFO Audio: (44100, -16, 2), driver ...
INFO Controller connected: <your pad> (controller, instance 0)
```

The `Display:` line says which display mode worked. "scaled fullscreen + vsync"
is the best case. Any other mode still works, but tell me which one it was.
The line `Controller connected: ... (joystick, ...)` instead of `(controller,
...)` means SDL didn't recognise the pad, and `controls.json` may need its
button numbers.
