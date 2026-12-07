import cv2
import numpy as np
from mss import mss
import pyautogui
import time
import random

print("Beginnt in 5")
time.sleep(5)


sct = mss()

# Bildschirmgröße dynamisch holen
def px(x_ratio, y_ratio):
    w, h = pyautogui.size()
    return (x_ratio * w, y_ratio * h)

# Linienbewegung für Truppenplatzierung
def drag_line(start, end, steps=10):
    x1, y1 = start
    x2, y2 = end
    for i in range(steps + 1):
        t = i / steps
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t
        pyautogui.moveTo(px(x, y))
        pyautogui.click()
        time.sleep(0.05)

# Auf Template clicken
def clickOnTemplate(template_path, threshold=0.7):
    """
    Sucht das Vergleichs-Template auf dem Bildschirm und klickt darauf, wenn gefunden.
    Returns True, wenn geklickt wurde, False sonst.
    """
    # Template laden
    template = cv2.imread(template_path)
    if template is None:
        print("[WARN] Vergleichs-Template nicht gefunden:", template_path)
        return False

    template_gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    w, h = template_gray.shape[::-1]

    # Screenshot vom Bildschirm
    screenshot = sct.grab(sct.monitors[1])
    img = np.array(screenshot)
    img_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Template Matching
    result = cv2.matchTemplate(img_gray, template_gray, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)

    # Prüfen, ob der Match groß genug ist
    if max_val < threshold:
        return False  # Template nicht gefunden

    # Klickposition in der Mitte des gefundenen Bereichs
    x = max_loc[0] + w // 2
    y = max_loc[1] + h // 2

    pyautogui.moveTo(x, y)
    pyautogui.click()

    return True

# Schauen ob Template da ist

def checkTemplate(template_path, threshold=0.8):

    # Template laden
    template = cv2.imread(template_path)
    if template is None:
        print("[WARN] Template nicht gefunden:", template_path)
        return 0  # kein Absturz

    template_gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    w, h = template_gray.shape[::-1]

    # Screenshot
    screenshot = sct.grab(sct.monitors[1])
    img = np.array(screenshot)
    img_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Template Matching
    result = cv2.matchTemplate(img_gray, template_gray, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, _ = cv2.minMaxLoc(result)

    # Treffer?
    if max_val >= threshold:
        return 1
    else:
        return 0

def Attack():
    clickOnTemplate('Dataset/attackButton1.png')

Attack()
