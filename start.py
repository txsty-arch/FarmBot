import cv2
import numpy as np
from mss import mss
import pyautogui
import glob
import time
import random
import math
import tkinter as tk
import threading
import os

# Arbeitsverzeichnis auf den Ordner dieser Datei setzen, damit relative Pfade
# wie 'Dataset/...' unabhaengig davon funktionieren, von wo das Skript gestartet wird.
os.chdir(os.path.dirname(os.path.abspath(__file__)))

running = False  # wird von der Steuerungs-GUI gesetzt/gelöscht

# mss haelt intern Thread-lokale Handles (DC/BitBlt) - eine gemeinsame Instanz
# ueber Threads hinweg zu benutzen crasht mit "no attribute 'srcdc'". Deshalb
# pro Thread eine eigene Instanz.
_thread_local = threading.local()

def _get_sct():
    if not hasattr(_thread_local, "sct"):
        _thread_local.sct = mss()
    return _thread_local.sct

# Referenzauflösung (Templates wurden bei dieser Auflösung aufgenommen)
REFERENCE_W = 1920
REFERENCE_H = 1080

# Bildschirmgröße dynamisch holen
def px(x_ratio, y_ratio):
    w, h = pyautogui.size()
    return (x_ratio * w, y_ratio * h)

# Zufaelliger Versatz (in Pixeln, pro Richtung) fuer Truppen- und Heldenplatzierung,
# damit nicht jeder Angriff pixelgenau gleich aussieht. Nicht zu gross waehlen,
# sonst landen Truppen ausserhalb der erlaubten Zone und werden nicht platziert.
PLACE_JITTER_PX = 15

def jitter(x, y, max_px=None):
    """Verschiebt einen Bildschirmpunkt zufaellig um bis zu max_px nach links/rechts/oben/unten."""
    if max_px is None:
        max_px = PLACE_JITTER_PX
    return (x + random.uniform(-max_px, max_px), y + random.uniform(-max_px, max_px))

def get_scaled_screenshot():
    """Screenshot holen und auf Referenzauflösung skalieren."""
    screen_w, screen_h = pyautogui.size()
    sct = _get_sct()
    screenshot = sct.grab(sct.monitors[1])
    img = np.array(screenshot)
    if img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    if screen_w != REFERENCE_W or screen_h != REFERENCE_H:
        img = cv2.resize(img, (REFERENCE_W, REFERENCE_H), interpolation=cv2.INTER_LINEAR)
    return img

def scale_coords_to_screen(x_ref, y_ref):
    """Koordinaten von Referenzauflösung auf echte Bildschirmgröße umrechnen."""
    screen_w, screen_h = pyautogui.size()
    x = int(x_ref * screen_w / REFERENCE_W)
    y = int(y_ref * screen_h / REFERENCE_H)
    return x, y

# Linienbewegung für Truppenplatzierung

def drag_line(start, end, spacing_px=60, skip_start=False):
    x1, y1 = start
    x2, y2 = end

    w, h = pyautogui.size()

    dx = (x2 - x1) * w
    dy = (y2 - y1) * h
    distance = math.hypot(dx, dy)

    steps = max(1, int(distance // spacing_px))

    old_pause = pyautogui.PAUSE
    pyautogui.PAUSE = 0.025  # etwas Zeit zwischen den Klicks, sonst registriert das Spiel nicht jede Truppe

    start_i = 1 if skip_start else 0
    for i in range(start_i, steps + 1):
        t = i / steps
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t
        cx, cy = px(x, y)
        pyautogui.click(*jitter(cx, cy))  # moveTo + click in einem Aufruf

    pyautogui.PAUSE = old_pause


# Graustufen-Templates nur einmal von der Platte laden statt bei jedem Check
_gray_template_cache = {}

def _load_gray_template(template_path):
    if template_path not in _gray_template_cache:
        template = cv2.imread(template_path)
        if template is None:
            print("[WARN] Template nicht gefunden:", template_path)
            return None
        _gray_template_cache[template_path] = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    return _gray_template_cache[template_path]

def get_gray_screenshot():
    return cv2.cvtColor(get_scaled_screenshot(), cv2.COLOR_BGR2GRAY)

def findTemplate(template_path, img_gray, threshold=0.8):
    """
    Sucht das Template in einem bereits aufgenommenen Graustufen-Screenshot.
    Returns Bildschirmkoordinaten der Treffer-Mitte oder None. So koennen mehrere
    Templates mit nur einem Screenshot geprueft werden.
    """
    template_gray = _load_gray_template(template_path)
    if template_gray is None:
        return None
    tw, th = template_gray.shape[::-1]

    result = cv2.matchTemplate(img_gray, template_gray, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)

    if max_val < threshold:
        return None

    # Mitte des Treffers in Referenzkoordinaten, dann auf Bildschirm skalieren
    return scale_coords_to_screen(max_loc[0] + tw // 2, max_loc[1] + th // 2)

# Auf Template clicken
def clickOnTemplate(template_path, threshold=0.7):
    """
    Sucht das Vergleichs-Template auf dem Bildschirm und klickt darauf, wenn gefunden.
    Returns True, wenn geklickt wurde, False sonst.
    """
    pos = findTemplate(template_path, get_gray_screenshot(), threshold)
    if pos is None:
        return False

    pyautogui.click(*pos)  # moveTo + click in einem Aufruf (spart eine PAUSE)
    return True

#Drag Down funktion
def dragDown(distance_ratio=0.185, delay=0.2):
        """distance_ratio: Anteil der Bildschirmhöhe zum Ziehen (default ~200px bei 1080p)"""
        screen_w, screen_h = pyautogui.size()
        distance = int(screen_h * distance_ratio)

        x = screen_w // 2
        y = screen_h // 2

        pyautogui.moveTo(x, y, duration=0.1)
        pyautogui.mouseDown()
        pyautogui.moveTo(x, y + distance, duration=0.2)
        pyautogui.mouseUp()

        time.sleep(delay)

# Schauen ob Template da ist
def checkTemplate(template_path, threshold=0.8):
    return 0 if findTemplate(template_path, get_gray_screenshot(), threshold) is None else 1

# Wartet, bis eines der Templates sichtbar ist (z.B. die Walkyren-Leiste im
# Kampf). Statt den Ladebildschirm zu erkennen (der sich staendig veraendert und
# deshalb schwer zu matchen ist), wird direkt auf den Zielbildschirm gewartet.
# Kein Puffer nach dem Treffer: sobald das Bild erkannt ist, geht es sofort weiter.
def waitForTemplate(templates, timeout=60):
    if isinstance(templates, str):
        templates = (templates,)
    start = time.time()
    while running:
        img_gray = get_gray_screenshot()  # ein Screenshot fuer alle Templates
        if any(findTemplate(t, img_gray) is not None for t in templates):
            return True
        if time.time() - start > timeout:
            print("[WARN] Keines der Templates erschienen, mache trotzdem weiter:", templates)
            return False
        time.sleep(0.05)
    return False

# Wartet, bis der Angriff beginnt (Walkyren-Symbol in der Truppenleiste sichtbar).
def waitForValkyries(timeout=60):
    return waitForTemplate('Dataset/walkyre.png', timeout)

# Statistik fuer die Fallstudie: Timer startet beim ersten Klick auf den
# Attack-Button, jeder weitere Klick wird mitgezaehlt. Beim Beenden wird das
# Ergebnis ausgegeben und an farm_statistik.log angehaengt.
STATS_LOG = 'farm_statistik.log'
_stats_lock = threading.Lock()
def _empty_stats():
    return {"start": None, "attacks": 0, "success": 0, "timeout": 0}

farm_stats = _empty_stats()

def reset_farm_stats():
    with _stats_lock:
        farm_stats.update(_empty_stats())

def count_attack_click():
    with _stats_lock:
        if farm_stats["start"] is None:
            farm_stats["start"] = time.time()
        farm_stats["attacks"] += 1

def count_battle_result(result):
    # result: "success" (endBattle erschienen) oder "timeout" (wegen Zeit abgebrochen)
    with _stats_lock:
        farm_stats[result] += 1

def log_farm_stats(mode):
    # Nimmt die Werte und setzt sie zurueck - so wird jeder Lauf nur einmal geloggt
    with _stats_lock:
        stats = dict(farm_stats)
        farm_stats.update(_empty_stats())
    if stats["start"] is None:
        return
    total = time.time() - stats["start"]
    average = total / stats["attacks"]
    total_s = int(round(total))
    finished = stats["success"] + stats["timeout"]
    quote = "{:.1f} %".format(100 * stats["success"] / finished) if finished else "-"
    entry = "\n".join([
        "[{}] {}".format(time.strftime('%Y-%m-%d %H:%M:%S'), mode),
        "Gesamtzeit: {} s ({:02d}:{:02d}:{:02d})".format(
            total_s, total_s // 3600, total_s % 3600 // 60, total_s % 60),
        "Attack-Klicks: {}".format(stats["attacks"]),
        "Durchschnitt: {:.1f} s pro Angriff".format(average),
        "Erfolgreich (End Battle): {}".format(stats["success"]),
        "Abgebrochen (Zeit): {}".format(stats["timeout"]),
        "Erfolgsquote: {}".format(quote),
    ]) + "\n"  # Leerzeile trennt die einzelnen Laeufe in der Datei
    print(entry)
    try:
        with open(STATS_LOG, 'a', encoding='utf-8') as f:
            f.write(entry + '\n')
    except OSError as e:
        print("[WARN] Statistik konnte nicht gespeichert werden:", e)

# Platziert die aktuell ausgewaehlte Truppe rundum (Walkyren-Linien).
# skip_start=True bei den Anschluss-Segmenten, da deren Startpunkt bereits
# als Endpunkt des vorherigen Segments geklickt wurde - sonst haeufen sich
# Truppen an den Verbindungspunkten (v.a. oben in der Mitte).
def place_troops_around():
    drag_line((0.50, 0.05), (0.91, 0.62))
    drag_line((0.91, 0.62), (0.766, 0.829), skip_start=True)
    drag_line((0.50, 0.05), (0.08, 0.613), skip_start=True)
    drag_line((0.08, 0.613), (0.237, 0.829), skip_start=True)
    # Aufraeumen: die Linien haben nur so viele Klickpunkte wie ihre Laenge
    # hergibt, nicht so viele wie tatsaechlich im Lager sind. Ueberschuessige
    # Truppen daher am Mittelpunkt nachtraeglich abladen (Klicks ins Leere
    # sind harmlos, sobald keine Truppen mehr uebrig sind).
    pyautogui.moveTo(jitter(*px(0.50, 0.05)))
    old_pause = pyautogui.PAUSE
    pyautogui.PAUSE = 0.025
    for i in range(15):
        pyautogui.doubleClick()
    pyautogui.PAUSE = old_pause

# Attack Automatismus
def Attack():
    if not running:
        return
    if clickOnTemplate('Dataset/attackButton1.png'):
        count_attack_click()
    waitForTemplate('Dataset/findAMatch.png')
    clickOnTemplate('Dataset/findAMatch.png')
    waitForTemplate('Dataset/attackButton2.png')
    clickOnTemplate('Dataset/attackButton2.png')
    waitForValkyries()

    # Waehrend des Angriffs kurze Pausen zwischen allen pyautogui-Aktionen
    # (Default 0.1s pro Aufruf); am Ende wird der alte Wert wiederhergestellt.
    attack_old_pause = pyautogui.PAUSE
    pyautogui.PAUSE = 0.01

    # Rauszoomen und nach oben ziehen
    for _ in range(10):
        pyautogui.scroll(-5000) # scrollt nach unten → rauszoomen
        time.sleep(0.03)


    dragDown(delay=0.1)


    clickOnTemplate('Dataset/walkyre.png')
    place_troops_around()



    #Heros platzieren - auf den Walkyren-Linien verteilt (ganz rechts, ganz links,
    #halb rechts oben, halb links oben). Welcher Held wo landet ist egal.
    #Erst pruefen, welche Helden bei diesem Angriff ueberhaupt verfuegbar sind
    #(z.B. koennte einer noch am Heilen sein), dann die gefundenen auf die
    #4 Positionen verteilen - mehr als 4 nimmt der Angriff ohnehin nicht mit.
    hero_positions = [
        px(0.91, 0.62),     # ganz rechts
        px(0.08, 0.613),    # ganz links
        px(0.705, 0.335),   # halb rechts oben (Mitte der oberen rechten Linie)
        px(0.29, 0.3315),   # halb links oben (Mitte der oberen linken Linie)
    ]
    hero_templates = [
        'Dataset/helden/kingAuswahl.png',
        'Dataset/helden/gladiatorAuswahl.png',
        'Dataset/helden/wardenAuswahl.png',
        'Dataset/helden/prinzAuswahl.png',
        'Dataset/helden/queenAuswahl.png',
        'Dataset/helden/dragonDukeAuswahl.png',
    ]
    # Ein einziger Screenshot fuer alle Helden: liefert gleich die Position des
    # Buttons in der Leiste, dadurch kein erneutes Suchen vor jedem Klick.
    bar_gray = get_gray_screenshot()
    available_heroes = [p for p in (findTemplate(t, bar_gray) for t in hero_templates) if p is not None]

    # Gleich mit dem selben Screenshot pruefen, welche Event-Truppen (Dataset/
    # eventTroops/event1.png, event2.png, ...) ueberhaupt in der Leiste sind.
    available_events = [t for t in sorted(glob.glob('Dataset/eventTroops/event*.png'))
                        if findTemplate(t, bar_gray) is not None]

    for hero_button, hero_pos in zip(available_heroes, hero_positions):
        pyautogui.click(*hero_button)
        pyautogui.click(*jitter(*hero_pos))


    # Zauber auswählen und zufällig platzieren
    clickOnTemplate('Dataset/beben.png')
    for _ in range(13):
        x = random.uniform(0.30, 0.60)
        y = random.uniform(0.40, 0.70)
        pyautogui.click(*px(x, y))

    # Heldenfaehigkeiten zuenden (auf die platzierten Helden klicken). Die
    # Faehigkeits-Buttons erscheinen erst, wenn der Held gelandet ist - ein
    # einzelner Screenshot direkt nach den Zaubern verpasst sie daher leicht.
    # Deshalb bis zu 3s lang immer wieder frisch pruefen, bis alle platzierten
    # Helden gezuendet wurden (nach jeder Zuendung ein neuer Screenshot).
    placed_templates = [
        'Dataset/helden/kingPlaced.png',
        'Dataset/helden/gladiatorPlaced.png',
        'Dataset/helden/wardenPlaced.png',
        'Dataset/helden/prinzPlaced.png',
        'Dataset/helden/queenPlaced.png',
        'Dataset/helden/dragonDukePlaced.png',
    ]
    remaining = list(placed_templates)
    ignited = 0
    ignite_start = time.time()
    heroes_placed = min(len(available_heroes), len(hero_positions))
    while remaining and ignited < heroes_placed and time.time() - ignite_start < 3 and running:
        placed_gray = get_gray_screenshot()
        for placed_template in remaining:
            pos = findTemplate(placed_template, placed_gray)
            if pos is not None:
                pyautogui.click(*pos)
                remaining.remove(placed_template)
                ignited += 1
                time.sleep(0.15)  # kleiner Abstand zwischen den Zuendungen
                break  # nach jedem Klick neuen Screenshot machen
        else:
            time.sleep(0.05)  # noch kein Button bereit - kurz warten, erneut pruefen

    # Event-Truppen (vorhin erkannt) genauso platzieren wie die Walkyren.
    for event_template in available_events:
        if clickOnTemplate(event_template):
            place_troops_around()

    pyautogui.PAUSE = attack_old_pause


    # Kampf laufen lassen, aber sofort abbrechen sobald endBattle.png auftaucht
    # (ab da sind schon 50% erreicht, dann lohnt sich Weiterwarten nicht mehr).
    # surrender.png wird erst nach 18s in Betracht gezogen (Truppen sollen erst
    # eine Chance auf die 50% bekommen), danach aber - genau wie endBattle.png -
    # wiederholt geprueft, nicht nur einmalig. Ein einzelner Check kann den Button
    # leicht in einem schlechten Frame (Animation/Overlay) verpassen; dann wuerde
    # ueberhaupt nicht mehr geklickt und der Bot haengt bis zum naechsten
    # Angriffs-Zyklus bzw. dem natuerlichen Kampfende fest.
    # Fuer die Erfolgsquote: endBattle = erfolgreich, surrender bzw. Ablauf der
    # 180s = wegen Zeit abgebrochen. Wird der Bot mitten im Kampf gestoppt,
    # zaehlt der Angriff gar nicht.
    battle_start = time.time()
    battle_result = None
    while time.time() - battle_start < 180 and running:
        elapsed = time.time() - battle_start
        if checkTemplate('Dataset/endBattle.png') == 1:
            clickOnTemplate('Dataset/endBattle.png')
            battle_result = "success"
            break
        if elapsed > 18 and checkTemplate('Dataset/surrender.png') == 1:
            clickOnTemplate('Dataset/surrender.png')
            battle_result = "timeout"
            break
        time.sleep(1)
    if battle_result is None and running:
        battle_result = "timeout"
    if battle_result is not None:
        count_battle_result(battle_result)

    time.sleep(0.5)
    if checkTemplate('Dataset/okay.png') == 1:
        clickOnTemplate('Dataset/okay.png')
    # Einzelner Check nach fixer Wartezeit hat den Button verpasst, wenn die
    # Erschein-Animation laenger dauert (Match liegt dann mitten in der
    # Animation unter dem Threshold) - deshalb wie bei endBattle/surrender
    # wiederholt pruefen statt nur einmal.
    return_home_start = time.time()
    while time.time() - return_home_start < 8 and running:
        if checkTemplate('Dataset/returnHome.png') == 1:
            clickOnTemplate('Dataset/returnHome.png')
            break
        time.sleep(0.3)
    # Warten, bis das Dorf wieder da ist (Angriffsbutton oder ein Popup davor)
    waitForTemplate(('Dataset/attackButton1.png', 'Dataset/X.png', 'Dataset/X2.png', 'Dataset/okay.png'))

    # Nach der Rueckkehr ins Dorf kann ein Popup auftauchen (X, X2 oder Okay-Button).
    # Falls vorhanden wegklicken, sonst direkt mit dem naechsten Angriff weitermachen.
    for popup_template in ('Dataset/X.png', 'Dataset/X2.png', 'Dataset/okay.png'):
        if checkTemplate(popup_template) == 1:
            clickOnTemplate(popup_template)
            break


# Funktion zum Wall finden(Farben)
def clickOnWall(template_path, threshold=0.9):
    template = cv2.imread(template_path, cv2.IMREAD_COLOR)
    if template is None:
        print("[WARN] Template nicht gefunden:", template_path)
        return False

    tw, th = template.shape[1], template.shape[0]

    # Screenshot auf Referenzauflösung skaliert (Farbe)
    img = get_scaled_screenshot()

    result = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)

    if max_val < threshold:
        return False

    x_ref = max_loc[0] + tw // 2
    y_ref = max_loc[1] + th // 2
    x, y = scale_coords_to_screen(x_ref, y_ref)

    pyautogui.moveTo(x, y)
    pyautogui.click()

    return True


# Funktion zum Wall finden checken
def checkWall(template_path, threshold=0.9):
    template = cv2.imread(template_path, cv2.IMREAD_COLOR)
    if template is None:
        print("[WARN] Template nicht gefunden:", template_path)
        return False

    # Screenshot auf Referenzauflösung skaliert (Farbe)
    img = get_scaled_screenshot()

    result = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, _ = cv2.minMaxLoc(result)

    return max_val >= threshold


# Mauer-Templates wurden bei unterschiedlichem Zoom aufgenommen (wall16/17 sind
# ~85px gross, im rausgezoomten Dorf ist eine Mauer aber nur ~20-30px). Deshalb
# in mehreren Groessen suchen; die beste Groesse pro Level wird gemerkt, damit
# die naechste Suche schnell geht.
WALL_THRESHOLD = 0.8
WALL_SCALES = [round(s, 2) for s in np.arange(0.2, 1.61, 0.1)]  # grob, danach fein um den Besten
_wall_scale = {}
# Im ganz rausgezoomten Dorf passt Groesse x0.2 (Mauer-Test vom 13.11.: wall16
# mit 0.97). Wird zuerst probiert, damit gleich die erste Suche schnell ist.
WALL_DEFAULT_SCALE = 0.2

_color_template_cache = {}

def _load_color_template(template_path):
    if template_path not in _color_template_cache:
        template = cv2.imread(template_path, cv2.IMREAD_COLOR)
        if template is None:
            print("[WARN] Template nicht gefunden:", template_path)
            return None
        _color_template_cache[template_path] = template
    return _color_template_cache[template_path]

def findWallLevel(n, img=None):
    """
    Sucht eine Mauer von Level n. Returns (score, (x_ref, y_ref), scale) des
    besten Treffers in Referenzkoordinaten, auch wenn er unter der Schwelle liegt.
    """
    template = _load_color_template('Dataset/Mauern/wall{}.png'.format(n))
    if template is None:
        return 0.0, None, None
    if img is None:
        img = get_scaled_screenshot()

    def match(scale):
        t = cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if min(t.shape[:2]) < 8:
            return -1.0, None
        result = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        return max_val, (max_loc[0] + t.shape[1] // 2, max_loc[1] + t.shape[0] // 2)

    # Erst die gemerkte Groesse probieren, sonst alle durchgehen. Ganz
    # rausgezoomt haben alle Mauern dieselbe Groesse, deshalb gilt eine bei
    # einem Level gefundene Groesse auch als erster Versuch fuer die anderen.
    known = _wall_scale.get(n, _wall_scale.get('last', WALL_DEFAULT_SCALE))
    if known is not None:
        score, pos = match(known)
        if score >= WALL_THRESHOLD:
            return score, pos, known
    best = (-1.0, None, None)
    for scale in WALL_SCALES:
        score, pos = match(scale)
        if score > best[0]:
            best = (score, pos, scale)
    if best[2] is not None:
        for scale in (round(best[2] - 0.05, 2), round(best[2] + 0.05, 2)):
            score, pos = match(scale)
            if score > best[0]:
                best = (score, pos, scale)
    if best[0] >= WALL_THRESHOLD:
        _wall_scale[n] = best[2]
        _wall_scale['last'] = best[2]
    return best

def clickOnWallLevel(n):
    score, pos, _ = findWallLevel(n)
    if pos is None or score < WALL_THRESHOLD:
        return False
    pyautogui.click(*scale_coords_to_screen(*pos))
    return True


# Einheitliche Upgrade-Buttons fuer alle Mauerlevel: der Preis ist im PNG
# durchsichtig (Alpha-Kanal) und wird beim Vergleich ignoriert, nur Hammer,
# "Verbessern" und das Waehrungssymbol oben rechts zaehlen.
UPGRADE_BUTTONS = {
    'elixir': 'Dataset/Mauern/elixirUpgrade.png',
    'gold': 'Dataset/Mauern/goldUpgrade.png',
}

# Die Mauer-Leiste mit den Upgrade-Buttons liegt immer unten mittig (bei
# 1080p etwa x=660-1260, y=800-930). Nur dort suchen: Masken-Matching ueber
# den ganzen Bildschirm dauert mehrere Sekunden, in diesem Ausschnitt nur
# einen Bruchteil davon. (links, oben, rechts, unten) in Referenzkoordinaten
UPGRADE_BAR = (400, 760, 1520, 970)

_masked_template_cache = {}

def _match_masked(img, template_path):
    if template_path not in _masked_template_cache:
        _masked_template_cache[template_path] = cv2.imread(template_path, cv2.IMREAD_UNCHANGED)
    template = _masked_template_cache[template_path]
    if template is None or template.shape[2] != 4:
        print("[WARN] Template (mit Transparenz) nicht gefunden:", template_path)
        return None, None
    bgr = template[:, :, :3]
    mask = cv2.merge([template[:, :, 3]] * 3)
    result = cv2.matchTemplate(img, bgr, cv2.TM_CCOEFF_NORMED, mask=mask)
    # Masken-Matching kann bei einfarbigen Flaechen inf/nan liefern
    return np.nan_to_num(result, nan=-1, posinf=-1, neginf=-1), bgr.shape[:2]

def findUpgradeButton(currency, img=None):
    """
    Sucht den Upgrade-Button der gewuenschten Waehrung ('elixir' oder 'gold').
    Gold- und Elixier-Button sehen bis auf das Symbol gleich aus, deshalb
    matchen beide Templates auf beiden Buttons recht hoch. Entscheidend ist,
    welches Template an derselben Stelle besser passt.
    Returns (score, (x_ref, y_ref)) des besten Treffers oder (0.0, None).
    """
    other = 'gold' if currency == 'elixir' else 'elixir'
    if img is None:
        img = get_scaled_screenshot()
    left, top, right, bottom = UPGRADE_BAR
    bar = img[top:bottom, left:right]
    wanted, size = _match_masked(bar, UPGRADE_BUTTONS[currency])
    rival, _ = _match_masked(bar, UPGRADE_BUTTONS[other])
    if wanted is None or rival is None:
        return 0.0, None
    th, tw = size

    # Nur Stellen, an denen die gewuenschte Waehrung besser passt als die andere
    candidates = np.where(wanted > rival, wanted, -1)
    _, max_val, _, max_loc = cv2.minMaxLoc(candidates)
    return max_val, (left + max_loc[0] + tw // 2, top + max_loc[1] + th // 2)

def clickUpgradeButton(currency, threshold=0.85, found=None):
    """found: bereits gesuchtes (score, pos), spart eine zweite Suche."""
    score, pos = found if found is not None else findUpgradeButton(currency)
    if pos is None or score < threshold:
        return False
    pyautogui.click(*scale_coords_to_screen(*pos))
    return True


def zoomOutForWalls():
    """Rauszoomen und nach oben ziehen - ohne Pausen dazwischen."""
    old_pause = pyautogui.PAUSE
    pyautogui.PAUSE = 0
    for _ in range(10):
        pyautogui.scroll(-5000) # scrollt nach unten → rauszoomen
    dragDown(delay=0)
    pyautogui.PAUSE = old_pause


# Wall upgrade Funktion
def upgradeWallLevel(n):
    print("[{}] Upgrade Mauern (Level {})".format(time.strftime('%H:%M:%S'), n))
    zoomOutForWalls()

    # Erst so lange mit Elixier upgraden, bis gem.png kommt (Elixier leer),
    # Fenster mit dem X schliessen, dann dasselbe mit Gold.
    elixir = upgradeWallsUntilGem(n, 'elixir')
    closeGemWindow()
    gold = upgradeWallsUntilGem(n, 'gold')
    closeGemWindow()
    return elixir, gold


GEM = 'Dataset/Mauern/gem.png'
# Bestaetigen-Button je Waehrung (Elixier-Tropfen bzw. Goldmuenze auf dem
# gruenen Button). In Farbe verglichen, damit Gold und Elixier nicht
# verwechselt werden - in Graustufen sehen sich die Symbole zu aehnlich.
CONFIRM = {
    'elixir': 'Dataset/Mauern/bestaetigungE.png',
    'gold': 'Dataset/Mauern/bestaetigungG.png',
}
CONFIRM_THRESHOLD = 0.8

def findColorTemplate(template_path, img=None):
    """Returns (score, (x_ref, y_ref)) des besten Farb-Treffers oder (0.0, None)."""
    template = _load_color_template(template_path)
    if template is None:
        return 0.0, None
    if img is None:
        img = get_scaled_screenshot()
    result = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    th, tw = template.shape[:2]
    return max_val, (max_loc[0] + tw // 2, max_loc[1] + th // 2)

def confirmVisible(currency):
    return findColorTemplate(CONFIRM[currency])[0] >= CONFIRM_THRESHOLD

def clickConfirm(currency):
    score, pos = findColorTemplate(CONFIRM[currency])
    if pos is None or score < CONFIRM_THRESHOLD:
        return False
    pyautogui.click(*scale_coords_to_screen(*pos))
    return True

# Dieselben X-Buttons, die nach einem Angriff die Popups im Dorf schliessen
CLOSE_X = ('Dataset/X.png', 'Dataset/X2.png')

def waitUntil(condition, timeout=5, interval=0.1):
    """
    Wartet, bis condition() wahr ist, und geht dann sofort weiter. Der Timeout
    ist nur ein Sicherheitsnetz, falls ein Klick nicht angekommen ist - dann
    wird der Schritt einfach neu versucht, nicht abgebrochen.
    """
    start = time.time()
    while running:
        if condition():
            return True
        if time.time() - start > timeout:
            return False
        time.sleep(interval)
    return False

def gemVisible():
    return checkTemplate(GEM) == 1

def upgradeWallsUntilGem(n, currency):
    """
    Upgradet Mauern von Level n mit der Waehrung, bis gem.png erscheint (die
    Rohstoffe reichen nicht mehr). Kein Zeitlimit: jeder Schritt wartet, bis
    das naechste Template da ist. Stoppen geht jederzeit ueber den Button.
    Returns die Anzahl verbesserter Mauern.
    """
    print("[{}] Mauern Level {} mit {} upgraden, bis gem erscheint".format(
        time.strftime('%H:%M:%S'), n, currency))
    upgrades = 0
    while running:
        if gemVisible():
            print("  gem erkannt - {} ist leer".format(currency))
            break

        # 1. Mauer anklicken - wird keine gefunden, gleich nochmal suchen
        if not clickOnWallLevel(n):
            print("  Mauer Level {} nicht gefunden, suche erneut".format(n))
            time.sleep(0.3)
            continue

        # 2. Warten, bis der Upgrade-Button der Waehrung da ist, dann druecken
        button = [None]
        def button_visible():
            button[0] = findUpgradeButton(currency)
            return button[0][0] >= 0.85
        if not waitUntil(button_visible):
            print("  {}-Upgrade-Button nicht erkannt, neuer Versuch".format(currency))
            continue
        time.sleep(0.3)  # kurz warten, bis der Klick auch ankommt
        clickUpgradeButton(currency, found=button[0])

        # 3. Warten, bis Bestaetigen oder gem.png kommt
        if not waitUntil(lambda: gemVisible() or confirmVisible(currency)):
            print("  Bestaetigen nicht erkannt, neuer Versuch")
            continue
        if gemVisible():
            continue  # oben in der Schleife abbrechen
        if not clickConfirm(currency):
            continue

        # 4. Warten, bis das Bestaetigen-Fenster weg ist oder gem kommt (reicht
        #    der Rohstoff nicht, erscheint gem erst nach dem Bestaetigen)
        waitUntil(lambda: gemVisible() or not confirmVisible(currency), timeout=3)
        if not gemVisible():
            upgrades += 1
            print("  Mauer {} mit {} verbessert".format(upgrades, currency))

    print("  {} Mauer(n) mit {} verbessert".format(upgrades, currency))
    return upgrades

# Das X oben rechts im Upgrade-Fenster ist etwas groesser als die X nach dem
# Angriff (X.png passt dort nur mit 0.795, X2.png in 110 % Groesse mit 0.92).
# Deshalb in mehreren Groessen suchen.
X_SCALES = (0.9, 1.0, 1.1, 1.2)
X_THRESHOLD = 0.8

def findAnyX():
    """Sucht X.png und X2.png in mehreren Groessen. Returns Bildschirmposition des besten X oder None."""
    img_gray = get_gray_screenshot()
    best = (X_THRESHOLD, None)
    for t in CLOSE_X:
        template_gray = _load_gray_template(t)
        if template_gray is None:
            continue
        for scale in X_SCALES:
            tp = cv2.resize(template_gray, None, fx=scale, fy=scale)
            result = cv2.matchTemplate(img_gray, tp, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            if max_val >= best[0]:
                th, tw = tp.shape
                best = (max_val, scale_coords_to_screen(max_loc[0] + tw // 2, max_loc[1] + th // 2))
    return best[1]

def closeGemWindow():
    """
    Schliesst offene Fenster ausschliesslich ueber das X (X.png/X2.png) - kein
    Klick ins Leere. Die X werden nacheinander gesucht und gedrueckt: beim gem
    erst das X von "Du brauchst mehr ...", danach das vom Upgrade-Fenster, das
    erst sichtbar wird, wenn das vordere Fenster zu ist. Erscheint kurz nach
    einem Klick kein weiteres X mehr, ist alles zu.
    """
    for _ in range(5):  # nie mehr als 5 Fenster - Schutz gegen Endlosschleife
        found = [None]
        def x_visible():
            found[0] = findAnyX()
            return found[0] is not None
        if not waitUntil(x_visible, timeout=1.5):
            break
        target = found[0]
        print("  X gedrueckt bei", target)
        pyautogui.click(*target)
        # Warten, bis dieses X weg ist, bevor das naechste gesucht wird
        waitUntil(lambda: (lambda p: p is None or math.hypot(p[0] - target[0], p[1] - target[1]) > 30)(findAnyX()),
                  timeout=2)

def testMauerUpgrade(n):
    """
    Mauer-Test: genau ein Mauer-Durchlauf wie bei "Farmen + Mauern", nur ohne
    Angriffe davor - Elixier bis gem, X, Gold bis gem, X.
    Returns eine kurze Zusammenfassung fuer die Statuszeile.
    """
    print("[{}] Mauer-Test (Level {}): ein Durchlauf wie Farmen + Mauern".format(
        time.strftime('%H:%M:%S'), n))
    elixir, gold = upgradeWallLevel(n)
    return "Test fertig: {} Elixier, {} Gold".format(elixir, gold)


def spenden():
    clickOnTemplate('Dataset/chat.png')
    time.sleep(0.5)
    if checkTemplate('Dataset/spenden.png') == 0:
        time.sleep(0.5)
        clickOnTemplate('Dataset/closeChat.png')
    elif checkTemplate('Dataset/spenden.png')==1:
        clickOnTemplate('Dataset/spenden.png')
        for i in range(71):
            if not running:
                break
            if checkWall('Dataset/troops/troop{}.png'.format(i)) == True:

                for j in range(10):
                    clickOnWall('Dataset/troops/troop{}.png'.format(i))
                    time.sleep(0.3)

        time.sleep(0.5)
        clickOnTemplate('Dataset/closeChat.png')


#Spenden Attack und wall upgrade
def autospende(n):
    for i in range(99999):
        if not running:
            break
        print("[{}] Starte Angriffsserie (40 Angriffe)".format(time.strftime('%H:%M:%S')))
        for j in range(40):
            if not running:
                break
            spenden()
            time.sleep(0.5)
            Attack()

        upgradeWallLevel(11)

#Reine Farm-Funktion: nur Angriffe, kein Spenden, kein Mauern-Upgrade
def nurFarmen():
    while running:
        Attack()

#Spenden-Funktion: immer erst angreifen, dann einmal spenden
def spendenFarmen():
    while running:
        Attack()
        time.sleep(0.5)
        spenden()

#Attack und Mauern Upgraden: 20-30 zufaellige Angriffe, dann Mauer upgraden
def MauernFarmen(n):
    while running:
        angriffe = random.randint(20, 30)
        print("[{}] Starte Angriffsserie ({} Angriffe)".format(time.strftime('%H:%M:%S'), angriffe))
        for i in range(angriffe):
            if not running:
                break
            Attack()

        if not running:
            break

        upgradeWallLevel(n)
        time.sleep(0.5)


# --- Steuerungsfenster mit einem Toggle-Button je Funktion ---
# Farbpalette (dunkles Theme)
BG = "#16181d"
CARD = "#1f232b"
BORDER = "#2b303a"
TEXT = "#e6e8ec"
MUTED = "#8b93a1"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2f6fd8"
DANGER = "#dc4a4a"
DANGER_HOVER = "#c23d3d"
BTN = "#2a2f39"
BTN_HOVER = "#343a46"
DISABLED_FG = "#555c69"
STATUS_COLORS = {"idle": "#6b7280", "running": "#22c55e", "stopping": "#f59e0b", "error": DANGER}

FONT = "Segoe UI"


def show_control_window():
    global running

    root = tk.Tk()
    root.title("Clasher Grader")
    # Fenster laesst sich mit der Maus groesser ziehen; die Startgroesse wird
    # am Ende aus dem Inhalt berechnet, damit kein Button abgeschnitten ist.
    root.resizable(True, True)
    root.attributes("-topmost", True)
    root.configure(bg=BG)

    content = tk.Frame(root, bg=BG)
    content.pack(fill=tk.BOTH, expand=True, padx=18, pady=16)

    # Kopfzeile: Titel + Statusanzeige
    tk.Label(content, text="Clasher Grader", font=(FONT, 16, "bold"),
             bg=BG, fg=TEXT, anchor="w").pack(fill=tk.X)

    status_row = tk.Frame(content, bg=BG)
    status_row.pack(fill=tk.X, pady=(2, 12))
    status_dot = tk.Canvas(status_row, width=10, height=10, bg=BG, highlightthickness=0)
    status_dot.pack(side=tk.LEFT, padx=(1, 7))
    dot = status_dot.create_oval(1, 1, 9, 9, fill=STATUS_COLORS["idle"], outline="")
    status = tk.Label(status_row, text="Gestoppt", font=(FONT, 10), bg=BG, fg=MUTED, anchor="w")
    status.pack(side=tk.LEFT, fill=tk.X)

    def set_status(text, kind):
        status.config(text=text, fg=TEXT if kind == "running" else MUTED)
        status_dot.itemconfig(dot, fill=STATUS_COLORS[kind])

    # Einstellungen: Mauer-Level
    level_card = tk.Frame(content, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    level_card.pack(fill=tk.X, pady=(0, 14))
    tk.Label(level_card, text="Mauer-Level", font=(FONT, 10), bg=CARD, fg=MUTED).pack(
        side=tk.LEFT, padx=12, pady=9)
    level_var = tk.IntVar(value=17)
    level_spin = tk.Spinbox(level_card, from_=8, to=19, width=4, textvariable=level_var,
                            font=(FONT, 11, "bold"), justify="center",
                            bg=BTN, fg=TEXT, buttonbackground=BTN, insertbackground=TEXT,
                            relief=tk.FLAT, bd=0, highlightthickness=0,
                            selectbackground=ACCENT, selectforeground=TEXT)
    level_spin.pack(side=tk.RIGHT, padx=12, pady=9, ipady=2)

    btn_frame = tk.Frame(content, bg=BG)
    btn_frame.pack(fill=tk.X)

    # Name der Funktion, die gerade laeuft (oder None)
    active_label = [None]

    def make_button(text, primary=False):
        normal, hover = (ACCENT, ACCENT_HOVER) if primary else (BTN, BTN_HOVER)
        btn = tk.Button(btn_frame, text=text, font=(FONT, 11, "bold" if primary else "normal"),
                        bg=normal, fg=TEXT, activebackground=hover, activeforeground=TEXT,
                        disabledforeground=DISABLED_FG, relief=tk.FLAT, bd=0,
                        highlightthickness=0, cursor="hand2", pady=7)
        btn.colors = (normal, hover)
        btn.bind("<Enter>", lambda e: btn["state"] != tk.DISABLED and btn.config(bg=btn.colors[1]))
        btn.bind("<Leave>", lambda e: btn.config(bg=btn.colors[0]))
        btn.pack(fill=tk.X, pady=4)
        return btn

    def style_button(btn, normal, hover):
        btn.colors = (normal, hover)
        btn.config(bg=normal)

    farm_btn = make_button("Nur Farmen", primary=True)
    mauern_btn = make_button("Farmen + Mauern")
    spenden_btn = make_button("Spenden")
    test_btn = make_button("Mauer-Test")

    buttons = {
        farm_btn: ("Nur Farmen", (ACCENT, ACCENT_HOVER)),
        mauern_btn: ("Farmen + Mauern", (BTN, BTN_HOVER)),
        spenden_btn: ("Spenden", (BTN, BTN_HOVER)),
        test_btn: ("Mauer-Test", (BTN, BTN_HOVER)),
    }

    def set_idle():
        set_status("Gestoppt", "idle")
        for btn, (text, colors) in buttons.items():
            btn.config(text=text, state=tk.NORMAL, cursor="hand2")
            style_button(btn, *colors)
        active_label[0] = None

    def set_running(active_btn, label_text):
        set_status(f"{label_text} läuft...", "running")
        for btn in buttons:
            if btn is active_btn:
                btn.config(text=f"■  {label_text} stoppen")
                style_button(btn, DANGER, DANGER_HOVER)
            else:
                btn.config(state=tk.DISABLED, cursor="arrow")
                style_button(btn, CARD, CARD)
        active_label[0] = label_text

    def run_worker(target, label_text):
        reset_farm_stats()
        result = None
        try:
            result = target()
        finally:
            log_farm_stats(label_text)
        root.after(0, set_idle)
        # Der Mauer-Test liefert eine Zusammenfassung fuer die Statuszeile
        if isinstance(result, str):
            root.after(0, lambda: set_status(result, "idle"))

    # Wird das Fenster waehrend eines Laufs geschlossen, endet der Worker-Thread
    # sofort mit - die Statistik deshalb vorher noch schreiben.
    def on_close():
        if active_label[0] is not None:
            log_farm_stats(active_label[0])
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    def read_level():
        try:
            level = int(level_var.get())
        except (tk.TclError, ValueError):
            set_status("Ungültiges Level!", "error")
            return None
        if not (8 <= level <= 19):
            set_status("Level muss 8-19 sein!", "error")
            return None
        return level

    def toggle(btn, label_text, make_target):
        global running
        if active_label[0] == label_text:
            running = False
            btn.config(state=tk.DISABLED, cursor="arrow")
            set_status("Stoppt...", "stopping")
            return
        target = make_target()
        if target is None:
            return
        running = True
        set_running(btn, label_text)
        threading.Thread(target=run_worker, args=(target, label_text), daemon=True).start()

    def mauern_target():
        level = read_level()
        return None if level is None else (lambda: MauernFarmen(level))

    def test_target():
        level = read_level()
        return None if level is None else (lambda: testMauerUpgrade(level))

    farm_btn.config(command=lambda: toggle(farm_btn, "Nur Farmen", lambda: nurFarmen))
    test_btn.config(command=lambda: toggle(test_btn, "Mauer-Test", test_target))
    mauern_btn.config(command=lambda: toggle(mauern_btn, "Farmen + Mauern", mauern_target))
    spenden_btn.config(command=lambda: toggle(spenden_btn, "Spenden", lambda: spendenFarmen))

    # Startgroesse: so hoch, wie der Inhalt braucht, plus etwas Luft, und
    # mittig auf dem Bildschirm. Kleiner als der Inhalt geht nicht.
    root.update_idletasks()
    win_w = max(380, root.winfo_reqwidth())
    win_h = root.winfo_reqheight() + 40
    root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
    x = (root.winfo_screenwidth() - win_w) // 2
    y = (root.winfo_screenheight() - win_h) // 2
    root.geometry(f"{win_w}x{win_h}+{x}+{y}")

    root.mainloop()


show_control_window()
