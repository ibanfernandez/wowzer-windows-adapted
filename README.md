# Wowzer - World of Warcraft Fishing Bot (Windows Version)
## Python & OpenCV Bot Adapted for Windows

This project is a Windows-adapted fork of [fjpereny's wowzer](https://github.com/fjpereny/wowzer), originally designed for Linux systems. The bot has been modified to work with Windows display drivers and includes several improvements.

## 🔄 Major Changes & Improvements

- Replaced Linux-specific X11 display handlers with Windows-compatible alternatives
- Improved template matching for better fishing bob detection
- Implemented high-precision lure detection with configurable threshold parameters (>0.725 correlation)
- Added support for multiple fishing zones
- Enhanced FPS performance in screen capture
- Implemented more robust error handling

## 🛠️ Requirements

- Python 3.x
- OpenCV (`opencv-python`)
- PyAutoGUI
- Pillow
- NumPy
- MSS (for improved screen capture)

## 📦 Installation

1. Clone this repository:
```bash
git clone https://github.com/ibanfernandez/wowzer-windows-adapted
cd wowzer
```

2. Install required packages:
```bash
pip install opencv-python pillow numpy pyautogui mss
```

## 🚀 Usage

1. Open World of Warcraft
2. Position your character in a fishing spot
3. Run the bot:
```bash
python src/wowzer.py
```

4. Available commands:
- `S`: Start screen capture
- `F`: Start fishing
- `Z`: Set fishing zone
- `Q`: Quit

## 🎯 Supported Fishing Zones

- Azshara
- Dustwallow
- Feralas
- Stormwind
- Tanaris
- Hinterlands

## ⚠️ Important Notes

- This bot is for educational purposes only
- Make sure to have fishing skill learned and fishing rod equipped
- The bot works best with default UI settings
- Position the fishing action in slot 1 of your action bar

## 🤝 Credits

- Original project by [Frank Pereny](https://github.com/fjpereny/wowzer)
- Windows adaptation and improvements by [Iban Fernández]

## 📝 License

This project is licensed under the GNU General Public License v3.0 - see the [LICENSE](LICENSE) file for details.

[![Tutorial Youtube Video Link](https://img.youtube.com/vi/TCzMkWkpMS4/0.jpg)](https://www.youtube.com/watch?v=TCzMkWkpMS4)


This project is part of an educational tutorial on AI and computer vision using Python and OpenCV.  This project will introduce basic Python and OpenCV techniques for automation.  In this tutorial, we will be creating a fully functional AI capable of performing fishing in World of Warcraft.  The video series can be found on Youtube at https://www.youtube.com/watch?v=TCzMkWkpMS4.

