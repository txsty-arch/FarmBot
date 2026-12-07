"""
Hilfsskript zum Erstellen neuer Template-Bilder (z.B. fuer Dataset/Mauern).

Ablauf:
1. Skript starten, Spiel (Google Play Games Fenster) an die richtige Stelle bringen
   (z.B. Baubildschirm mit sichtbarer Mauer Level 18).
2. Nach dem Countdown oeffnet sich ein Fenster mit dem aktuellen Screenshot.
3. Mit der Maus ein moeglichst kleines, eindeutiges Rechteck um das Icon/den
   Button ziehen (z.B. nur die Mauer-Kachel, nicht den ganzen Bildschirm).
4. ENTER druecken zum Bestaetigen, ESC zum Abbrechen.
5. Dateiname eingeben (ohne .png) -> wird in Dataset/Mauern/ gespeichert.

Nutzt dieselbe Bildschirm-Logik wie start.py (mss + Referenzaufloesung 1920x1080),
damit die Templates zur Aufloesung passen, mit der der Bot spaeter vergleicht.
"""

import cv2
import numpy as np
from mss import mss
import pyautogui
import time
import os

REFERENCE_W = 1920
REFERENCE_H = 1080

SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Dataset", "Mauern")

sct = mss()


def get_scaled_screenshot():
    screen_w, screen_h = pyautogui.size()
    screenshot = sct.grab(sct.monitors[1])
    img = np.array(screenshot)
    if img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    if (screen_w, screen_h) != (REFERENCE_W, REFERENCE_H):
        img = cv2.resize(img, (REFERENCE_W, REFERENCE_H), interpolation=cv2.INTER_LINEAR)
    return img


def main():
    os.makedirs(SAVE_DIR, exist_ok=True)

    print("Bringe das Spiel jetzt an die richtige Stelle (z.B. Mauer sichtbar).")
    for n in range(5, 0, -1):
        print(f"Screenshot in {n}...")
        time.sleep(1)

    img = get_scaled_screenshot()

    roi = cv2.selectROI("Bereich auswaehlen (ENTER=bestaetigen, ESC=abbrechen)", img, showCrosshair=True)
    cv2.destroyAllWindows()

    x, y, w, h = roi
    if w == 0 or h == 0:
        print("Kein Bereich ausgewaehlt, abgebrochen.")
        return

    crop = img[y:y + h, x:x + w]

    filename = input("Dateiname ohne .png (z.B. wall18): ").strip()
    if not filename:
        print("Kein Dateiname eingegeben, abgebrochen.")
        return

    out_path = os.path.join(SAVE_DIR, filename + ".png")
    cv2.imwrite(out_path, crop)
    print(f"Gespeichert: {out_path}  ({w}x{h}px)")


if __name__ == "__main__":
    main()
