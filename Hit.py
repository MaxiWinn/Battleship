import random

# Schiffe: (Name, Länge, Anzahl)
SHIPS = [
    ("Battleship", 4, 1),
    ("Cruiser",     3, 2),
    ("Destroyer",  2, 3),
    ("Submarine",  1, 4),
]

LEER    = 0   # Wasser, noch nicht beschossen
SCHIFF  = "S" # Schiff (intern – für Gegner unsichtbar)
TREFFER = "X" # Beschossen und Schiff getroffen
WASSER  = "O" # Beschossen, aber nur Wasser


class Board:
    def __init__(self):
        # 10x10 Raster, alles Wasser am Anfang
        self.grid = [[LEER] * 10 for _ in range(10)]
        # Liste aller platzierten Schiffe:
        # [{"name": ..., "zellen": [(r,c), ...], "treffer": set()}]
        self.ships = []

    # ------------------------------------------------------------------
    # Schiffe platzieren
    # ------------------------------------------------------------------

    def place_ships(self):
        """Platziert alle Schiffe zufällig auf dem Board."""
        for name, length, count in SHIPS:
            for _ in range(count):
                self._place_one(name, length)

    def _place_one(self, name, length):
        """Versucht solange zufällige Positionen bis eine passt."""
        while True:
            horizontal = random.choice([True, False])
            if horizontal:
                r = random.randint(0, 9)
                c = random.randint(0, 9 - length)
                zellen = [(r, c + i) for i in range(length)]
            else:
                r = random.randint(0, 9 - length)
                c = random.randint(0, 9)
                zellen = [(r + i, c) for i in range(length)]

            # Prüfen ob alle Zellen frei sind
            if all(self.grid[r][c] == LEER for r, c in zellen):
                for r, c in zellen:
                    self.grid[r][c] = SCHIFF
                self.ships.append({
                    "name":    name,
                    "zellen":  zellen,
                    "treffer": set()
                })
                return

    # ------------------------------------------------------------------
    # Schuss verarbeiten
    # ------------------------------------------------------------------

    def schuss(self, row, col):
        """
        Verarbeitet einen Schuss auf (row, col).
        Gibt zurück: "treffer", "versenkt", "wasser" oder "ungültig"
        """
        zelle = self.grid[row][col]

        if zelle in (TREFFER, WASSER):
            return "ungültig"  # bereits beschossen

        if zelle == SCHIFF:
            self.grid[row][col] = TREFFER
            # Welches Schiff wurde getroffen?
            schiff = self._finde_schiff(row, col)
            schiff["treffer"].add((row, col))
            if set(schiff["zellen"]) == schiff["treffer"]:
                return "versenkt"
            return "treffer"

        # Wasser
        self.grid[row][col] = WASSER
        return "wasser"

    def _finde_schiff(self, row, col):
        for s in self.ships:
            if (row, col) in s["zellen"]:
                return s
        return None

    # ------------------------------------------------------------------
    # Spielende prüfen
    # ------------------------------------------------------------------

    def alle_versenkt(self):
        """True wenn alle Schiffe vollständig versenkt wurden."""
        return all(
            set(s["zellen"]) == s["treffer"]
            for s in self.ships
        )

    # ------------------------------------------------------------------
    # Anzeige (für Tests im Terminal)
    # ------------------------------------------------------------------

    def anzeigen(self, zeige_schiffe=True):
        """Gibt das Spielfeld im Terminal aus."""
        print("   " + " ".join(str(i) for i in range(10)))
        for r in range(10):
            zeile = []
            for c in range(10):
                z = self.grid[r][c]
                if z == SCHIFF and not zeige_schiffe:
                    zeile.append(".")  # Schiff verstecken (Gegner-Sicht)
                elif z == LEER:
                    zeile.append(".")
                else:
                    zeile.append(str(z))
            print(f"{r:2} " + " ".join(zeile))


# ------------------------------------------------------------------
# Schritt 3: KI – Hunt & Target
# ------------------------------------------------------------------

class KI:
    def __init__(self):
        # Alle noch nicht beschossenen Felder
        self.offen = [(r, c) for r in range(10) for c in range(10)]
        # Target-Modus: Warteschlange mit Kandidaten nach einem Treffer
        self.targets = []

    def naechster_schuss(self):
        """Gibt (row, col) für den nächsten KI-Schuss zurück."""
        if self.targets:
            # Target-Modus: nächsten Kandidaten nehmen
            return self.targets.pop(0)
        else:
            # Hunt-Modus: zufälliges offenes Feld
            return random.choice(self.offen)

    def ergebnis(self, row, col, resultat):
        """
        Muss nach jedem Schuss aufgerufen werden.
        resultat = "treffer", "versenkt", "wasser"
        """
        # Feld aus der offenen Liste entfernen
        if (row, col) in self.offen:
            self.offen.remove((row, col))

        if resultat == "treffer":
            # Nachbarzellen als neue Kandidaten hinzufügen
            for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nr, nc = row + dr, col + dc
                if (0 <= nr <= 9 and 0 <= nc <= 9
                        and (nr, nc) in self.offen
                        and (nr, nc) not in self.targets):
                    self.targets.append((nr, nc))

        elif resultat == "versenkt":
            # Schiff versenkt → Target-Liste leeren, zurück zu Hunt
            self.targets.clear()


# ------------------------------------------------------------------
# Schritt 4: Flask-API
# ------------------------------------------------------------------
from flask import Flask, request, jsonify, render_template

app = Flask(__name__)

# Globaler Spielstand (ein Spiel gleichzeitig)
spiel = {}

def neues_spiel():
    """Erstellt ein frisches Spiel – Spieler platziert selbst."""
    spieler_board = Board()
    # Spieler platziert im Frontend – keine place_ships() hier
    ki_board = Board()
    ki_board.place_ships()
    spiel["spieler"] = spieler_board
    spiel["ki_board"] = ki_board
    spiel["ki"]       = KI()
    spiel["gewonnen"] = None

def board_als_json(board, zeige_schiffe):
    """Wandelt ein Board-Grid in eine JSON-freundliche Liste um."""
    # Zellen komplett versenkter Schiffe markieren
    versenkt_zellen = set()
    for s in board.ships:
        if set(s["zellen"]) == s["treffer"]:
            for z in s["zellen"]:
                versenkt_zellen.add(z)

    grid = []
    for r in range(10):
        zeile = []
        for c in range(10):
            z = board.grid[r][c]
            if (r, c) in versenkt_zellen:
                zeile.append("V")        # versenkt – immer sichtbar
            elif z == SCHIFF and not zeige_schiffe:
                zeile.append(LEER)       # Schiffe verstecken
            else:
                zeile.append(z)
        grid.append(zeile)
    return grid


def schiffe_status(board):
    """Gibt Liste der Schiffe mit Versenkt-Status zurück."""
    return [
        {
            "name":     s["name"],
            "groesse":  len(s["zellen"]),
            "versenkt": set(s["zellen"]) == s["treffer"]
        }
        for s in board.ships
    ]


@app.route("/new")
def new_game():
    neues_spiel()
    return jsonify({
        "phase":        "placement",
        "spieler_grid": board_als_json(spiel["spieler"], zeige_schiffe=True),
        "ki_grid":      board_als_json(spiel["ki_board"],  zeige_schiffe=False),
    })


@app.route("/place", methods=["POST"])
def place():
    data       = request.get_json()
    placements = data["placements"]   # [{row, col, horizontal}, ...]
    board      = spiel["spieler"]
    board.grid = [[LEER] * 10 for _ in range(10)]
    board.ships = []

    schiff_liste = [(name, length) for name, length, count in SHIPS for _ in range(count)]

    for i, p in enumerate(placements):
        name, length = schiff_liste[i]
        row   = int(p["row"])
        col   = int(p["col"])
        horiz = bool(p["horizontal"])
        zellen = [(row, col + j) for j in range(length)] if horiz else [(row + j, col) for j in range(length)]

        for r, c in zellen:
            if not (0 <= r <= 9 and 0 <= c <= 9):
                return jsonify({"fehler": f"{name} out of bounds"}), 400
            if board.grid[r][c] != LEER:
                return jsonify({"fehler": f"{name} overlaps"}), 400

        for r, c in zellen:
            board.grid[r][c] = SCHIFF
        board.ships.append({"name": name, "zellen": zellen, "treffer": set()})

    return jsonify({
        "phase":           "battle",
        "spieler_grid":    board_als_json(spiel["spieler"], zeige_schiffe=True),
        "ki_grid":         board_als_json(spiel["ki_board"],  zeige_schiffe=False),
        "spieler_schiffe": schiffe_status(spiel["spieler"]),
        "ki_schiffe":      schiffe_status(spiel["ki_board"]),
        "gewonnen":        None
    })


@app.route("/shoot", methods=["POST"])
def shoot():
    if spiel.get("gewonnen"):
        return jsonify({"fehler": "Spiel bereits beendet"}), 400

    data = request.get_json()
    row, col = int(data["row"]), int(data["col"])

    # --- Spieler schießt auf KI-Board ---
    spieler_resultat = spiel["ki_board"].schuss(row, col)
    if spieler_resultat == "ungültig":
        return jsonify({"fehler": "Bereits beschossen"}), 400

    ki_schuss = None
    ki_resultat = None

    if spiel["ki_board"].alle_versenkt():
        spiel["gewonnen"] = "spieler"
    else:
        # --- KI schießt auf Spieler-Board ---
        kr, kc = spiel["ki"].naechster_schuss()
        ki_resultat = spiel["spieler"].schuss(kr, kc)
        spiel["ki"].ergebnis(kr, kc, ki_resultat)
        ki_schuss = {"row": kr, "col": kc}

        if spiel["spieler"].alle_versenkt():
            spiel["gewonnen"] = "ki"

    return jsonify({
        "spieler_schuss":    {"row": row, "col": col, "resultat": spieler_resultat},
        "ki_schuss":         ki_schuss,
        "ki_resultat":       ki_resultat,
        "spieler_grid":      board_als_json(spiel["spieler"],  zeige_schiffe=True),
        "ki_grid":           board_als_json(spiel["ki_board"],   zeige_schiffe=False),
        "spieler_schiffe":   schiffe_status(spiel["spieler"]),
        "ki_schiffe":        schiffe_status(spiel["ki_board"]),
        "gewonnen":          spiel.get("gewonnen")
    })


@app.route("/state")
def state():
    if not spiel:
        return jsonify({"fehler": "Kein Spiel aktiv"}), 400
    return jsonify({
        "spieler_grid":    board_als_json(spiel["spieler"], zeige_schiffe=True),
        "ki_grid":         board_als_json(spiel["ki_board"],  zeige_schiffe=False),
        "spieler_schiffe": schiffe_status(spiel["spieler"]),
        "ki_schiffe":      schiffe_status(spiel["ki_board"]),
        "gewonnen":        spiel.get("gewonnen")
    })


@app.route("/")
def index():
    return render_template("index.html")


if __name__ == "__main__":
    app.run(debug=True)
