# Clasher_Final

Python-Bot, der einen automatisierten Farmprozess in **Clash of Clans** umsetzt.
Der Bot erkennt den Spielzustand ausschließlich über **Bildverarbeitung mit OpenCV**
(Template-Matching auf Screenshots) und steuert das Spiel per Maus und Tastatur.

## Funktionen

- **Angriffs-Loop** – sucht einen Gegner, platziert Truppen und Helden, wartet
  auf das Kampfende und kehrt ins Dorf zurück
- **Mauer-Upgrade** – nach einer zufälligen Anzahl von Angriffen (20–30) werden
  Mauern eines wählbaren Levels (8–19) mit Gold oder Elixier aufgewertet, bis
  die Ressourcen aufgebraucht sind
- **Spenden** – öffnet den Clan-Chat, erkennt Spendenanfragen und spendet die
  passenden Truppen
- **Statistik** – misst pro Lauf Gesamtzeit, Anzahl der Angriffe,
  durchschnittliche Dauer pro Angriff und Erfolgsquote und schreibt sie in
  `farm_statistik.log`
- **Bedienoberfläche** – Steuerungsfenster (Tkinter) mit Start/Stopp je Modus
  und Statusanzeige

## Wie OpenCV eingesetzt wird

Alle Entscheidungen des Bots beruhen auf dem Vergleich von Screenshots mit
Referenzbildern aus `Dataset/` (`cv2.matchTemplate`, `TM_CCOEFF_NORMED`):

- **Navigation durch den Angriff** – erkennt, welcher Button gerade sichtbar
  ist und gedrückt werden muss
- **Warten statt fester Pausen** – statt pauschal zu warten (z. B. beim
  Ladebildschirm), prüft der Bot laufend, ob der nächste Button erscheint, und
  reagiert sofort. Das spart pro Angriff deutlich Zeit
- **Mauer-Erkennung** – Mauern werden in mehreren Skalierungsstufen gesucht
  (Multi-Scale-Matching), da ihre Größe je nach Zoomstufe variiert; Upgrade-
  Buttons werden mit Masken abgeglichen, damit der Hintergrund nicht stört
- **Auflösungsunabhängig** – Screenshots werden auf eine Referenzauflösung von
  1920×1080 skaliert, Klickkoordinaten werden zurückgerechnet

## Modi

| Modus             | Ablauf                                                        |
|-------------------|---------------------------------------------------------------|
| Nur Farmen        | Angriffe in Endlosschleife                                    |
| Farmen + Mauern   | 20–30 Angriffe, danach Mauern des gewählten Levels upgraden   |
| Spenden           | Abwechselnd angreifen und Clan-Spenden erledigen              |
| Mauer-Test        | Testet nur das Mauer-Upgrade, ohne Angriffe                   |

## Technologien

- Python 3.12
- OpenCV, NumPy – Bilderkennung
- mss – schnelle Bildschirmaufnahme
- PyAutoGUI – Maus- und Tastatursteuerung
- Tkinter – Bedienoberfläche
- threading – Bot läuft im Hintergrund, die Oberfläche bleibt bedienbar

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Getestet unter Windows mit Clash of Clans über Google Play Games.

## Nutzung

```bash
python start.py
```

Im Steuerungsfenster das Mauer-Level wählen und den gewünschten Modus starten.
Ein erneuter Klick auf denselben Button stoppt den Bot.

**Hilfsskripte:**
- `capture_template.py` – nimmt neue Referenzbilder für den Bildabgleich auf
- `take cords.py` – ermittelt Bildschirmkoordinaten

## Projektstruktur

```
├── start.py               # Bot-Logik und Oberfläche
├── capture_template.py    # Referenzbilder aufnehmen
├── take cords.py          # Koordinaten ermitteln
├── requirements.txt
└── Dataset/
    ├── Mauern/            # Mauern, Upgrade- und Bestätigungs-Buttons
    ├── troops/            # Truppen für die Spendenfunktion
    ├── helden/            # Helden
    └── *.png              # Buttons für Navigation und Angriff
```

## Hinweis

Privates Lernprojekt zu Bildverarbeitung und Automatisierung. Kein offizielles
Projekt von Supercell und nicht mit Supercell verbunden. Automatisierung
verstößt gegen die Nutzungsbedingungen von Clash of Clans – die Nutzung
erfolgt auf eigene Verantwortung.