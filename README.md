# Wowzer - World of Warcraft Fishing Bot (Windows Version)
## Python & OpenCV Bot Adapted for Windows

This project is a Windows-adapted fork of [fjpereny's wowzer](https://github.com/fjpereny/wowzer), originally designed for Linux systems. The bot has been modified to work with Windows display drivers and includes several improvements.

## 🌊 WoW Forever version

This version is being adapted to World of Warcraft: Forever and has **not been tested in that game yet**. The version that worked in Classic is kept in the `v0.0.1-classic` tag and in the `main` branch.

- Calibration command, to teach the bot how the bobber looks in your game
- `Auto` zone, which follows the movement of the bobber instead of fixed colours
- Fishing can be stopped with `F10`, and stops by itself if the game loses focus
- It gives up after 10 casts in a row without finding the bobber
- Dustwallow and Feralas detect bites again
- Lure and clams are off by default. Turn them on in `config.json`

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
6. `F`: start fishing, and switch to the game

Other commands: `P` stop, `Z` set zone, `Q` quit. Moving the mouse to a corner of the main screen also stops the bot.

The original template is used until you calibrate. Calibrate again if the light changes a lot. All calibrations are used together, and each one is a `calibrated_*.png` file in `src/fishing/assets` that you can delete.

## ⚙️ Settings

`config.json` is read each time you start fishing.

| Setting | Meaning |
| --- | --- |
| `window_title` | Text in the title of the game window |
| `match_threshold` | Lower it if the bobber is not found, raise it if it clicks elsewhere |
| `min_color_contrast` | Rejects waves that look like the bobber. Lower it to 0.08 in fog or haze |
| `search_region` | Part of the window to search: left, top, right, bottom, from 0 to 1 |
| `dip_pixels` | `Auto` zone: how far the bobber must sink. Raise it if it clicks too early |
| `splash_drop` | `Auto` zone: how much the image must change. Raise it if it clicks too early |
| `zone` | Zone selected at start |
| `presets` | Settings that change in one zone. `Ventormenta` is the one for Stormwind in Forever; `Stormwind` has the Classic colours |
| `lure_enabled`, `clams_enabled` | Press keys 2 and 3 from time to time |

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

