# PurgeDir

![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.8+-blue)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)

PurgeDir is a small Python tool I built to scan folders and remove duplicate files.
It has a simple GUI and moves duplicates to the trash instead of deleting them permanently.

Nothing fancy — just something practical that works.

---

## Features

- Scan any folder for duplicates
- Safe deletion (files go to Trash)
- Simple dark UI
- Progress + event log
- Cancel scan anytime

---

## Requirements

- Python 3.8+
- customtkinter
- send2trash

Install dependencies:

```bash
pip install customtkinter send2trash
```
