# Wowzer - World of Warcraft Fishing Bot (Windows Version)
## Python & OpenCV Bot Adapted for Windows

This project is a Windows-adapted fork of [fjpereny's wowzer](https://github.com/fjpereny/wowzer), originally designed for Linux systems. The bot has been modified to work with Windows display drivers and includes several improvements.

## 🌊 WoW Forever version

This version is being adapted to World of Warcraft: Forever and has only had a **short first test in that game**. The version that worked in Classic is kept in the `v0.0.1-classic` tag and in the `main` branch.

- Calibration command, to teach the bot how the bobber looks in your game
- `Auto` zone, which follows the movement of the bobber instead of fixed colours
- `F10` starts and stops fishing from any window. If you leave the game it pauses, and goes on when you come back
- It gives up after 10 casts in a row without finding the bobber
- Dustwallow and Feralas detect bites again
- The terminal keeps the status and the controls on top, with the log below. Keys work without Enter
- The lure in slot 2 is renewed about every 10 minutes, with some drift. `L` turns it on and off
- Clams are off by default. Turn them on in `config.json`
- Human-like input: the mouse moves along curved paths at a speed that depends on the distance, clicks and keys have a variable hold time, and reactions and pauses vary. It takes short and long breaks on its own
- The curved mouse path is sent with absolute `SendInput` positions, so Windows pointer acceleration does not distort it and the cursor lands smoothly on the cork without a final jump. PyAutoGUI is no longer needed

## 🚀 Usage

Requires Windows and Python 3.10 or later.

```bash
git clone https://github.com/ibanfernandez/wowzer-windows-adapted
cd wowzer-windows-adapted
wowzer.bat
```

`wowzer.bat` installs the packages in `.venv` the first time.

1. Set the game to windowed (fullscreen) mode and turn on auto loot
2. Put Fishing in slot 1 of your action bar and equip the fishing rod
3. Point the camera at the water, with the bobber landing in the upper middle of the screen
4. `T`: test. Cast by hand. It must say `FOUND`, and `debug/test.png` shows where it would click
5. `C`: only if the test fails, calibrate by drawing a tight box around the bobber, and test again
6. `F10` in the game, or `F` in the terminal: start fishing

Other commands: `P` stop, `L` lure on or off, `Z` next zone, `Q` quit. Moving the mouse to a corner of the main screen also stops the bot.

The original template is used until you calibrate. Slot 2 must hold a macro that uses the lure on the fishing rod, which is inventory slot 16:

```text
/use Name of your lure
/use 16
```

Calibrate again if the light changes a lot. All calibrations are used together, and each one is a `calibrated_*.png` file in `src/fishing/assets` that you can delete.

## ⚙️ Settings

`config.json` is read each time you start fishing.

| Setting | Meaning |
| --- | --- |
| `window_title` | Text in the title of the game window |
| `start_stop_key` | Key from `f1` to `f12` that starts and stops fishing. Restart the bot after changing it |
| `match_threshold` | Lower it if the bobber is not found, raise it if it clicks elsewhere |
| `min_color_contrast` | Rejects waves that look like the bobber. Lower it to 0.08 in fog or haze |
| `search_region` | Part of the window to search: left, top, right, bottom, from 0 to 1 |
| `dip_pixels` | `Auto` zone: how far the bobber must sink. Raise it if it clicks too early |
| `splash_drop` | `Auto` zone: how much the image must change. Raise it if it clicks too early |
| `zone` | Zone selected at start |
| `presets` | Settings that change in one zone. `Ventormenta` is the one for Stormwind in Forever; `Stormwind` has the Classic colours |
| `lure_enabled`, `clams_enabled` | Press keys 2 and 3 from time to time |
| `lure_interval` | Seconds between lures, before the random drift |
| `human_profile` | `subtle` (faster, tidier), `balanced` or `cautious` (slower, shakier) |
| `break_enabled` | Take breaks every so often. While on a break it does not fish |
| `break_after` | `[min, max]` seconds fishing before a break |
| `break_duration` | `[min, max]` seconds each break lasts |
| `micro_pause_chance` | Chance (0 to 1) of a longer pause between two casts |
| `lapse_chance` | Chance (0 to 1) of reacting slowly after a bite |
| `lure_jitter` | How much the lure and clams intervals drift (0 = exact) |

## 📋 Logs

Each session is saved in `logs`, with the time and movement of every bite. When the bobber is barely recognised or missed, a picture is saved there too, up to 30 each time you start fishing. Pictures of missed bobbers show the whole game window, chat included. Nothing in that folder is uploaded to Git.

## 🧪 Tests

```bash
.venv\Scripts\python.exe -m unittest discover tests
```

## ⚠️ Important Notes

- This bot is for educational purposes only
- Blizzard forbids bots: using it on its servers can get your account banned
## 🤝 Credits

- Original project by [Frank Pereny](https://github.com/fjpereny/wowzer)
- Windows adaptation and improvements by [Iban Fernández]

## 📝 License

This project is licensed under the GNU General Public License v3.0 - see the [LICENSE](LICENSE) file for details.

[![Tutorial Youtube Video Link](https://img.youtube.com/vi/TCzMkWkpMS4/0.jpg)](https://www.youtube.com/watch?v=TCzMkWkpMS4)


This project is part of an educational tutorial on AI and computer vision using Python and OpenCV.  This project will introduce basic Python and OpenCV techniques for automation.  In this tutorial, we will be creating a fully functional AI capable of performing fishing in World of Warcraft.  The video series can be found on Youtube at https://www.youtube.com/watch?v=TCzMkWkpMS4.

