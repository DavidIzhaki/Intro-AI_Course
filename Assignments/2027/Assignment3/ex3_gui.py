"""Watch a controller play a problem, one action at a time.

    python ex3_gui.py                               p1_h600_easy, with your ex3.py
    python ex3_gui.py x4_h700_medium                another problem (python ex3_check.py --list shows them)
    python ex3_gui.py --controller ex3_random.py    another controller
    python ex3_gui.py --make x4 reset 150 hard      a problem built from its parts (see make_problem in ex3_check.py)
    python ex3_gui.py --seed 7                      another seed

Press Start. Then Step plays one action, Play plays on, and To end plays the rest of the run at once.
The list shows every action and what came of it; click one to see the state after it. Next seed starts
the next run, and the window keeps the average of the runs you finished.

The controller runs here, in this process and without a time limit, so you can watch it. For your
result as in grading, with the time limit, use ex3_check.py.

The side of the window shows the hidden numbers of the problem. They are for your eyes only: the
controller does not get them.

The drawing is the one of Assignment 1. Green shapes are islands (locations joined by roads). Squares
are ports, circles are other locations. A dashed line is a ferry route. T10 2/5 is truck 10 holding
weight 2 of 5; a grey truck with a cross is dead. F20 1/2 is ferry 20 with 1 of 2 trucks. A brown
label 30:7>5 is package 30 of weight 7, going to location 5; it turns dark green when delivered and
stays so until the round ends. A package on top of a truck is inside it, and a truck on top of a
ferry is aboard it.
"""
import argparse
import importlib.util
import itertools
import math
import os
import random
import sys
import threading
import time
import traceback
import tkinter as tk
from collections import Counter, defaultdict
from tkinter import font as tkfont
from tkinter import ttk

import ex3_check
import ext_logistics

CONTROLLERS = ("ex3.py", "ex3_random.py")
SPEEDS = {"slow": 1200, "normal": 600, "fast": 250, "very fast": 90}   # milliseconds for one action
FRAME_MS = 30
ERROR_LINES = 6         # the part of an error to show; the terminal gets all of it
RED, BLACK = "#b00020", "#222222"

# ---------------------------------------------------------------- the drawing of Assignment 1

WIDTH, HEIGHT = 860, 640
MARGIN_X, MARGIN_Y = 48, 30     # room for labels at the edges of the window
SHORE = 0.7             # land around a location, in map units (two joined locations are 1 apart)
SEA_GAP = 1.5           # the least sea between two islands, in map units
LONGEST_STRAIGHT = 8    # beyond this many links, a chain may turn back to fit the window
CURVE = 9               # the radius of the tightest curve of a long chain, in links
MOST_ZOOM = 150         # pixels for a map unit, so that a tiny problem does not fill the window with one island
SEA, ISLAND, ISLAND_EDGE, ROAD = "#cfe6f5", "#e7f0d4", "#a9c08a", "#8a8a7a"
LOCATION, PORT, INK = "#ffffff", "#ffe8a3", "#222222"
PACKAGE, DELIVERED, TRUCK_INK, DEAD = "#d9b98a", "#3f7f3f", "#ffffff", "#9e9e9e"
COLORS = ["#1f77b4", "#d62728", "#7b4fb0", "#c2185b", "#d95f02", "#00838f", "#8c564b", "#546e7a", "#2e7d32", "#827717"]
ANGLES = [2 * math.pi * k / 24 for k in range(24)]
# The ways to split the labels of a location: trucks go this way, packages the opposite way. Up is the first choice.
SIDES = [(math.sin(math.radians(a)), -math.cos(math.radians(a))) for a in (0, 25, -25, 50, -50, 75, -75, 90)]


def islands_of(game):
    """The groups of locations joined by roads."""
    group = list(range(game["Locations"]))

    def find(location):
        while group[location] != location:
            group[location] = group[group[location]]
            location = group[location]
        return location

    for a, b in game["Roads"]:
        group[find(a)] = find(b)
    islands = {}
    for location in range(game["Locations"]):
        islands.setdefault(find(location), []).append(location)
    return list(islands.values())


def spread(radius, links, rounds=120):
    """Places circles of the given radii, {name: radius}, and returns {name: (x, y)} around (0, 0).
    It starts from a ring and moves each pair in turn until it obeys its rule, the same way every time,
    so that a problem always looks the same."""
    around = defaultdict(list)
    for a, b in links:
        around[a].append(b)
        around[b].append(a)
    place = ring_of(radius, around)
    rules = distance_rules(radius, around)
    for step in range(rounds):
        for a, b, least, most in rules:
            dx, dy = place[a][0] - place[b][0], place[a][1] - place[b][1]
            distance = max(math.hypot(dx, dy), 0.01)
            wanted = max(distance, least)
            if step < rounds - 30:      # at the end only push, since many ferries may want more touching than can be
                wanted = min(wanted, most)
            push = (wanted - distance) / distance / 2
            place[a][0] += dx * push
            place[a][1] += dy * push
            place[b][0] -= dx * push
            place[b][1] -= dy * push
    middle_x = sum(p[0] for p in place.values()) / len(place)
    middle_y = sum(p[1] for p in place.values()) / len(place)
    return {n: (p[0] - middle_x, p[1] - middle_y) for n, p in place.items()}


def ring_of(radius, around):
    """Starting positions on a ring, in depth-first order, which keeps long chains from tangling."""
    order, stack = [], list(radius)[::-1]
    while stack:
        name = stack.pop()
        if name not in order:
            order.append(name)
            stack.extend(sorted(around[name], reverse=True))
    rng = random.Random(0)
    ring = sum(radius.values()) / math.pi
    return {n: [ring * math.cos(2 * math.pi * i / len(order)) + rng.random() / 10,
                ring * math.sin(2 * math.pi * i / len(order)) + rng.random() / 10] for i, n in enumerate(order)}


def distance_rules(radius, around):
    """A list of (a, b, least distance, most distance). Joined circles touch. Others are as far apart as the way
    along the links, a bit less for a long way so that a long chain can curve to fit the window, and never overlap."""
    names = list(radius)
    way = {(a, b): math.inf for a in names for b in names}
    for a in names:
        for b in around[a]:
            way[a, b] = radius[a] + radius[b]
    for middle, a, b in itertools.product(names, repeat=3):
        way[a, b] = min(way[a, b], way[a, middle] + way[middle, b])
    unit = 2 * sum(radius.values()) / len(names)
    rules = []
    for a, b in itertools.combinations(names, 2):
        touching = radius[a] + radius[b]
        along = min(way[a, b], LONGEST_STRAIGHT * unit) if way[a, b] < math.inf else 0
        chord = 2 * CURVE * unit * math.sin(along / (2 * CURVE * unit))
        rules.append((a, b, max(touching, chord), touching if b in around[a] else math.inf))
    return rules


def convex_hull(points):
    """The corners of the smallest convex shape around the points, in order."""
    points = sorted(set(points))

    def half(ordered):
        chain = []
        for x, y in ordered:
            while len(chain) > 1 and ((chain[-1][0] - chain[-2][0]) * (y - chain[-2][1])
                                      - (chain[-1][1] - chain[-2][1]) * (x - chain[-2][0])) <= 0:
                chain.pop()
            chain.append((x, y))
        return chain[:-1]

    return half(points) + half(points[::-1])


def box_around(spot, size):
    return spot[0] - size[0] / 2, spot[1] - size[1] / 2, spot[0] + size[0] / 2, spot[1] + size[1] / 2


def overlap(a, b):
    """The area shared by two boxes (left, top, right, bottom)."""
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def turned(point, angle):
    x, y = point
    return x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle)


class Layout:
    """Where everything goes, in map units. location: {location: (x, y)}. islands: a list of polygons.
    dock: {(ferry, port): (ux, uy, slot)}, the way from the port to the ferry, and its place in a pile of
    ferries going the same way."""

    def __init__(self, game):
        islands = islands_of(game)
        island_of = {location: i for i, members in enumerate(islands) for location in members}
        routes = [pair for _, ports, _ in game["Ferries"].values()
                  for pair in itertools.combinations(sorted(set(ports)), 2)]
        links = list({tuple(sorted((island_of[a], island_of[b]))) for a, b in routes if island_of[a] != island_of[b]})
        shapes = [spread(dict.fromkeys(members, 0.5), [(a, b) for a, b in game["Roads"] if a in members and a != b])
                  for members in islands]
        radii = [max(math.hypot(*p) for p in shape.values()) + SHORE for shape in shapes]
        centers = self.island_centers(radii, links)
        self.location, self.islands = {}, []
        shore = [turned((SHORE, 0), angle) for angle in ANGLES]
        for i, shape in enumerate(shapes):
            angle = self.best_turn(shape, i, centers, routes, island_of)
            for location, point in shape.items():
                x, y = turned(point, angle)
                self.location[location] = (centers[i][0] + x, centers[i][1] + y)
            self.islands.append(convex_hull([(self.location[n][0] + x, self.location[n][1] + y)
                                             for n in shape for x, y in shore]))
        xs = [x for polygon in self.islands for x, _ in polygon]
        ys = [y for polygon in self.islands for _, y in polygon]
        self.bounds = min(xs), min(ys), max(xs), max(ys)
        self.dock = self.docks(game)

    @staticmethod
    def island_centers(radii, links):
        """Spreads the islands as wide as it can, since the window is wider than it is high."""
        centers = spread({i: r + SEA_GAP / 2 for i, r in enumerate(radii)}, links)
        angle = max(ANGLES, key=lambda turn: sum(turned(p, turn)[0] ** 2 for p in centers.values()))
        return [turned(centers[i], angle) for i in range(len(radii))]

    @staticmethod
    def best_turn(shape, island, centers, routes, island_of):
        """Turns an island so that its ports face the islands their ferries go to. Apart from that, as wide as it can."""
        pulls = []
        for a, b in routes:
            for port, other in ((a, b), (b, a)):
                if port in shape and island_of[other] != island:
                    target = centers[island_of[other]]
                    pulls.append((shape[port], (target[0] - centers[island][0], target[1] - centers[island][1])))

        def score(angle):
            facing = sum(x * tx + y * ty for (x, y), (tx, ty) in ((turned(p, angle), t) for p, t in pulls))
            return facing + 0.01 * sum(turned(p, angle)[0] ** 2 for p in shape.values())

        return max(ANGLES, key=score)

    def docks(self, game):
        """A ferry docks on the side of the port that faces the other ports it serves."""
        docks = {}
        for f, (_, ports, _) in sorted(game["Ferries"].items()):
            for port in sorted(ports):
                x, y = self.location[port]
                dx = sum(self.location[other][0] - x for other in ports)
                dy = sum(self.location[other][1] - y for other in ports)
                length = math.hypot(dx, dy)
                ux, uy = (dx / length, dy / length) if length > 0.01 else (0.0, -1.0)
                same_way = [d for (_, q), d in docks.items() if q == port and ux * d[0] + uy * d[1] > 0.85]
                docks[f, port] = (ux, uy, len(same_way))
        return docks


def picture(state, problem):
    """The state of the engine as the drawing takes it. A delivered package lies at its goal."""
    trucks_t, ferries_t, packages_t, _ = state
    truck_at, truck_on, dead = {}, {}, set()
    for t, (kind, where), _, alive in trucks_t:
        truck_at[t], truck_on[t] = (where, None) if kind == "at" else (None, where)
        if not alive:
            dead.add(t)
    package_at = {p: goal for p, (_, _, goal) in problem["Packages"].items()}
    package_in = dict.fromkeys(problem["Packages"])
    for p, (kind, where) in packages_t:
        package_at[p], package_in[p] = (where, None) if kind == "at" else (None, where)
    return dict(truck_at=truck_at, truck_on=truck_on, dead=dead, ferry_at={f: port for f, port, _ in ferries_t},
                package_at=package_at, package_in=package_in)


class MapView(tk.Canvas):
    """Draws a problem and a state of it, as picture() gives it. With a second state and a fraction,
    it draws the trucks and ferries part of the way between them."""

    def __init__(self, parent, **options):
        super().__init__(parent, background=SEA, highlightthickness=0, width=WIDTH, height=HEIGHT, **options)
        self.game = self.layout = self.last = self.chosen_for = None
        self.bold, self.plain = (tkfont.nametofont("TkDefaultFont").copy() for _ in range(2))
        self.bold.configure(size=8, weight="bold")
        self.plain.configure(size=8)
        self.bind("<Configure>", lambda event: self.redraw())

    def set_game(self, game, state):
        self.game = game
        self.layout = Layout(game)
        self.chosen_for = None
        numbers = [*sorted(game["Trucks"]), *sorted(game["Ferries"])]
        self.colors = {number: COLORS[i % len(COLORS)] for i, number in enumerate(numbers)}
        line = self.bold.metrics("linespace")
        self.truck_box = self.box_for(self.bold, [f"T{t} {c}/{c} ✕" for t, (_, c) in game["Trucks"].items()], line + 3)
        self.ferry_box = self.box_for(self.bold, [f"F{f} {k}/{k}" for f, (_, _, k) in game["Ferries"].items()], line + 5)
        self.package_box = self.box_for(self.plain, [f"{p}:{w}>{g}" for p, (_, w, g) in game["Packages"].items()], line + 1)
        self.show(state)

    @staticmethod
    def box_for(font, texts, height):
        """A box that fits the longest of the texts."""
        return max((font.measure(text) for text in texts), default=0) + 8, height

    def redraw(self):
        if self.last:
            self.show(*self.last)

    def fit(self):
        """Chooses the zoom for the size of the window."""
        left, top, right, bottom = self.layout.bounds
        self.width, self.height = max(self.winfo_width(), 200), max(self.winfo_height(), 200)
        self.zoom = min(MOST_ZOOM, (self.width - 2 * MARGIN_X) / (right - left), (self.height - 2 * MARGIN_Y) / (bottom - top))
        self.shift_x = self.width / 2 - (left + right) / 2 * self.zoom
        self.shift_y = self.height / 2 - (top + bottom) / 2 * self.zoom
        self.radius = max(9, min(13, 0.34 * self.zoom))
        if self.zoom != self.chosen_for:
            self.chosen_for = self.zoom
            self.choose_sides()

    def choose_sides(self):
        """For each location, the first of SIDES where its labels cover the least of the map and of the labels so far.
        The busiest locations choose first. The labels are those of the start, and the goals of packages."""
        trucks, packages = Counter(place for place, _ in self.game["Trucks"].values()), Counter()
        for start, _, goal in self.game["Packages"].values():
            packages.update({start, goal})
        taken = [box_around(self.at(n), (2 * self.radius, 2 * self.radius)) for n in self.layout.location]
        taken += [box_around(self.docked(f, port), self.ferry_box) for f, port in self.layout.dock]
        far = 9999      # outside the window counts as covered
        taken += [(-far, -far, 0, far), (-far, -far, far, 0), (self.width, -far, far, far), (-far, self.height, far, far)]
        self.side = {}
        for location in sorted(self.layout.location, key=lambda n: -trucks[n] - packages[n]):
            counts = trucks[location] or 1, packages[location] or 1
            self.side[location] = min(SIDES, key=lambda side: sum(overlap(label, other)
                                                                 for label in self.boxes_at(location, side, *counts)
                                                                 for other in taken))
            taken += self.boxes_at(location, self.side[location], *counts)

    def boxes_at(self, location, side, trucks, packages):
        """The boxes of this many trucks and packages at a location, if its labels split this way."""
        opposite = -side[0], -side[1]
        return ([box_around(spot, self.truck_box) for spot in self.beside(location, side, trucks, self.truck_box)]
                + [box_around(spot, self.package_box) for spot in self.beside(location, opposite, packages, self.package_box)])

    def to_screen(self, x, y):
        return self.shift_x + x * self.zoom, self.shift_y + y * self.zoom

    def at(self, location):
        return self.to_screen(*self.layout.location[location])

    def show(self, state, following=None, fraction=0.0):
        self.last = (state, following, fraction)
        self.delete("all")
        self.fit()
        self.draw_map()
        now = self.positions(state)
        if following:
            later = self.positions(following)
            now = {k: (a[0] + (later[k][0] - a[0]) * fraction, a[1] + (later[k][1] - a[1]) * fraction)
                   for k, a in now.items()}
        self.draw_things(following if following and fraction >= 0.5 else state, now)

    def draw_map(self):
        game = self.game
        for polygon in self.layout.islands:
            corners = [c for point in polygon for c in self.to_screen(*point)]
            self.create_polygon(corners, fill=ISLAND, outline=ISLAND_EDGE, width=2)
        self.draw_routes()
        for a, b in game["Roads"]:
            if a != b:
                self.create_line(*self.at(a), *self.at(b), fill=ROAD, width=4)
        r = self.radius
        for location in range(game["Locations"]):
            x, y = self.at(location)
            shape = self.create_rectangle if location in game["Ports"] else self.create_oval
            shape(x - r, y - r, x + r, y + r, fill=PORT if location in game["Ports"] else LOCATION, outline=INK)
            self.create_text(x, y, text=str(location), fill=INK, font=self.bold)

    def draw_routes(self):
        """A dashed line for each pair of ports of a ferry. Ferries that share a pair get lines side by side."""
        sharing = defaultdict(list)
        for f, (_, ports, _) in sorted(self.game["Ferries"].items()):
            for pair in itertools.combinations(sorted(set(ports)), 2):
                sharing[pair].append(f)
        for (a, b), ferries in sharing.items():
            ax, ay = self.at(a)
            bx, by = self.at(b)
            length = max(math.hypot(bx - ax, by - ay), 1)
            across_x, across_y = (by - ay) / length, (ax - bx) / length
            for i, f in enumerate(ferries):
                gap = 5 * (i - (len(ferries) - 1) / 2)
                self.create_line(ax + across_x * gap, ay + across_y * gap, bx + across_x * gap, by + across_y * gap,
                                 fill=self.colors[f], width=2, dash=(6, 4))

    def beside(self, location, side, count, box):
        """Spots for count boxes, in rows of three, next to a location on the given side."""
        width, height = box
        columns, rows = min(count, 3), math.ceil(count / 3)
        x, y = self.at(location)
        reach = self.radius + 3 + abs(side[0]) * columns * width / 2 + abs(side[1]) * rows * height / 2
        return [(x + side[0] * reach + (i % 3 - (columns - 1) / 2) * width,
                 y + side[1] * reach + (i // 3 - (rows - 1) / 2) * height) for i in range(count)]

    def docked(self, ferry, port):
        """Where a ferry stands at a port: next to it, on the side of its route."""
        ux, uy, slot = self.layout.dock[ferry, port]
        x, y = self.at(port)
        width, height = self.ferry_box
        room_for_truck = self.truck_box[1] if uy > 0 else 0     # a truck aboard stands on top of the ferry
        reach = self.radius + 6 + abs(ux) * width / 2 + abs(uy) * (height / 2 + room_for_truck)
        reach += slot * (abs(ux) * width + abs(uy) * (height + room_for_truck) + 3)
        return x + ux * reach, y + uy * reach

    def positions(self, state):
        """Where each ferry, truck and package stands in this state, in pixels."""
        place = {("ferry", f): self.docked(f, port) for f, port in state["ferry_at"].items()}
        standing, aboard, lying, inside = (defaultdict(list) for _ in range(4))
        for t in sorted(state["truck_at"]):
            if state["truck_on"][t] is None:
                standing[state["truck_at"][t]].append(t)
            else:
                aboard[state["truck_on"][t]].append(t)
        for p in sorted(state["package_at"]):
            if state["package_in"][p] is None:
                lying[state["package_at"][p]].append(p)
            else:
                inside[state["package_in"][p]].append(p)
        truck_width, truck_height = self.truck_box
        package_height = self.package_box[1]
        for location, trucks in standing.items():
            spots = self.beside(location, self.side[location], len(trucks), self.truck_box)
            place.update((("truck", t), spot) for t, spot in zip(trucks, spots))
        for ferry, trucks in aboard.items():
            x, y = place["ferry", ferry]
            for i, t in enumerate(trucks):
                place["truck", t] = (x + (i - (len(trucks) - 1) / 2) * truck_width,
                                     y - (self.ferry_box[1] + truck_height) / 2)
        for location, packages in lying.items():
            ux, uy = self.side[location]
            spots = self.beside(location, (-ux, -uy), len(packages), self.package_box)
            place.update((("package", p), spot) for p, spot in zip(packages, spots))
        for truck, packages in inside.items():
            x, y = place["truck", truck]
            for i, p in enumerate(packages):
                place["package", p] = (x, y - (truck_height + package_height) / 2 - i * package_height)
        return place

    def label(self, spot, box, text, fill, outline, ink, font, width=1):
        x = max(box[0] / 2 + 1, min(spot[0], self.width - box[0] / 2 - 1))     # a label stays inside the window
        y = max(box[1] / 2 + 1, min(spot[1], self.height - box[1] / 2 - 1))
        self.create_rectangle(*box_around((x, y), box), fill=fill, outline=outline, width=width)
        self.create_text(x, y, text=text, fill=ink, font=font)

    def draw_things(self, state, place):
        game = self.game
        for f, (_, _, room) in sorted(game["Ferries"].items()):
            count = sum(1 for v in state["truck_on"].values() if v == f)
            self.label(place["ferry", f], self.ferry_box, f"F{f} {count}/{room}",
                       SEA, self.colors[f], self.colors[f], self.bold, 3)
        for t, (_, capacity) in sorted(game["Trucks"].items()):
            load = sum(game["Packages"][p][1] for p, v in state["package_in"].items() if v == t)
            if t in state["dead"]:
                self.label(place["truck", t], self.truck_box, f"T{t} {load}/{capacity} ✕", DEAD, INK, INK, self.bold)
            else:
                self.label(place["truck", t], self.truck_box, f"T{t} {load}/{capacity}",
                           self.colors[t], INK, TRUCK_INK, self.bold)
        for p, (_, weight, goal) in sorted(game["Packages"].items()):
            done = state["package_at"][p] == goal
            self.label(place["package", p], self.package_box, f"{p}:{weight}>{goal}",
                       DELIVERED if done else PACKAGE, INK, TRUCK_INK if done else INK, self.plain)


def fit_on_screen(window):
    """Fixes the size of a new window, so that messages take their room from the map, and keeps it on small screens."""
    window.update_idletasks()
    width = min(window.winfo_reqwidth(), window.winfo_screenwidth() - 20)
    height = min(window.winfo_reqheight(), window.winfo_screenheight() - 100)
    window.geometry(f"{width}x{height}+10+10")


# ---------------------------------------------------------------- one run of a controller

def load_controller(path, game):
    spec = importlib.util.spec_from_file_location("gui_controller", path)
    if spec is None or not os.path.isfile(path):
        raise FileNotFoundError(f"There is no Python file {path!r} here.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module             # dataclasses and pickle look the module up here
    spec.loader.exec_module(module)
    return module.Controller(game)


def outcome(action, before, after, reward, game):
    """What came of an action, in a few words."""
    name, args = ext_logistics.parse_action(action)
    gained = f", +{reward:g}" if reward else ""
    if name == "RESET":
        return "back to the start"
    if name == "UNLOAD" and before[3] == 1 and after == game.initial_state:
        return f"delivered, all done: goal reward, back to the start{gained}"
    trucks_before = {t: alive for t, _, _, alive in before[0]}
    trucks_after = {t: alive for t, _, _, alive in after[0]}
    if name in ("DRIVE", "BOARD") and trucks_before[args[0]] and not trucks_after[args[0]]:
        return f"truck {args[0]} died"
    if name == "SAIL":
        port = dict((f, port) for f, port, _ in after[1])[args[0]]
        return "ok" if port == args[2] else "failed, stayed" if port == args[1] else f"failed, drifted to {port}"
    if name == "UNLOAD" and args[0] not in dict(after[2]):
        return f"delivered{gained}"
    return "failed" if after == before else "ok"


class Run:
    """One run: the engine, the controller and what happened so far. start() and advance() run in a
    worker thread; the window only reads."""

    def __init__(self, problem, path, seed):
        self.problem, self.path, self.seed = problem, path, seed
        self.engine = ext_logistics.Engine(problem, seed)
        self.history = [(picture(self.engine.state, problem), "start")]     # the state after each line, and the line
        self.error = ""             # why the run stopped before its end
        self.ready = self.cancelled = False

    def start(self):
        self.game = ext_logistics.Game.from_problem(ext_logistics.public_part(self.problem))
        self.controller = load_controller(self.path, self.game)
        self.ready = True

    @property
    def over(self):
        return bool(self.error) or self.engine.done

    def advance(self):
        engine = self.engine
        self.game._set_progress(engine.total_reward, engine.last_reward, engine.steps_left)
        before = engine.state
        action = self.controller.choose_next_action(before)
        number = len(self.history)
        try:
            reward, after = engine.submit(action)
        except ext_logistics.IllegalAction as error:
            self.history.append((self.history[-1][0], f"{number:>3} {action!r:.40}  ILLEGAL"))
            self.error = (f"ILLEGAL ACTION {action!r:.80}: {error}. In grading, an illegal action gives a grade of 0"
                          " for the whole assignment.")
            return
        self.history.append((picture(after, self.problem),
                             f"{number:>3} {action}  {outcome(action, before, after, reward, self.game)}"))


# ---------------------------------------------------------------- the window

class Viewer(tk.Tk):
    def __init__(self, start, controller, seed):
        super().__init__()
        self.title("Island Logistics: watch a controller")
        self.names = {f"{name}  ({ex3_check.reward_type_of(name)})": name for name in ex3_check.PROBLEMS}
        self.run = self.worker = self.timer = self.poll = None     # timer: the animation; poll: the worker
        self.playing = self.hurrying = self.thinking = False
        self.shown, self.finished = 0, []          # the line on the map; the totals of the runs finished
        self.build_top(controller, seed)
        self.build_side()       # before the map, so that a small window takes its room from the map
        self.view = MapView(self)
        self.view.pack(side="left", fill="both", expand=True)
        self.choose(start)
        fit_on_screen(self)

    def build_top(self, controller, seed):
        top = ttk.Frame(self, padding=6)
        top.pack(side="top", fill="x")
        self.choice = ttk.Combobox(top, values=list(self.names), state="readonly", width=34)
        self.choice.pack(side="left")
        self.choice.bind("<<ComboboxSelected>>", lambda event: self.choose(self.names[self.choice.get()]))
        ttk.Label(top, text="Controller:").pack(side="left", padx=(10, 2))
        self.controller = ttk.Combobox(top, values=CONTROLLERS, width=16)
        self.controller.set(controller)
        self.controller.pack(side="left")
        self.controller.bind("<<ComboboxSelected>>", lambda event: self.forget_runs())
        ttk.Label(top, text="Seed:").pack(side="left", padx=(10, 2))
        self.seed = tk.StringVar(value=str(seed))
        ttk.Spinbox(top, from_=0, to=10 ** 6, textvariable=self.seed, width=6).pack(side="left")
        ttk.Button(top, text="Start", command=self.start).pack(side="left", padx=(10, 2))
        ttk.Button(top, text="Next seed", command=self.next_seed).pack(side="left")
        self.status = ttk.Label(self, padding=(6, 0, 6, 4), justify="left")
        self.status.pack(side="top", fill="x")
        self.status.bind("<Configure>", lambda event: self.status.configure(wraplength=event.width - 12))

    def build_side(self):
        side = ttk.Frame(self, padding=6)
        side.pack(side="right", fill="y")
        buttons = ttk.Frame(side)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Step", width=7, command=self.step).pack(side="left")
        self.play_button = ttk.Button(buttons, text="Play", width=7, command=self.toggle)
        self.play_button.pack(side="left")
        ttk.Button(buttons, text="To end", width=7, command=self.to_end).pack(side="left")
        self.speed = ttk.Combobox(side, values=list(SPEEDS), state="readonly", width=12)
        self.speed.set("normal")
        self.speed.pack(fill="x", pady=4)
        self.progress = ttk.Label(side, text="", justify="left")
        self.progress.pack(fill="x")
        frame = ttk.Frame(side)
        frame.pack(fill="both", expand=True)
        bar = ttk.Scrollbar(frame)
        bar.pack(side="right", fill="y")
        self.actions = tk.Listbox(frame, width=44, yscrollcommand=bar.set, exportselection=False, font="TkFixedFont")
        self.actions.pack(side="left", fill="both", expand=True)
        bar.configure(command=self.actions.yview)
        self.actions.bind("<<ListboxSelect>>", self.clicked)
        self.info = ttk.Label(side, text="", justify="left", wraplength=330, font="TkFixedFont")
        self.info.pack(fill="x", pady=(6, 0))

    def say(self, text, color=BLACK):
        self.status.configure(text=text, foreground=color)

    # ------------------------------------------------ choosing and starting

    def choose(self, name):
        self.drop_run()
        self.problem = ex3_check.PROBLEMS[name]
        self.choice.set(next(shown for shown, real in self.names.items() if real == name))
        self.forget_runs()
        start = ext_logistics.Game.from_problem(self.problem).initial_state
        self.view.set_game(self.problem, picture(start, self.problem))
        self.actions.delete(0, "end")
        self.info.configure(text=describe(self.problem))
        self.progress.configure(text=f"Horizon {self.problem['horizon']}, time limit in grading"
                                     f" {ex3_check.time_limit(self.problem):g} s")
        self.say("Press Start to run the controller on this problem.")

    def forget_runs(self):
        self.finished = []

    def drop_run(self):
        """Leaves the current run. A worker still busy with it ends by itself, and nobody looks at it."""
        self.stop()
        if self.run:
            self.run.cancelled = True
        if self.poll:
            self.after_cancel(self.poll)
        self.run = self.worker = self.poll = None
        self.thinking = False

    def next_seed(self):
        try:
            self.seed.set(str(int(self.seed.get()) + 1))
        except ValueError:
            self.seed.set("0")
        self.start()

    def start(self):
        try:
            seed = int(self.seed.get())
        except ValueError:
            self.say("The seed must be a whole number.", RED)
            return
        self.drop_run()
        self.run = Run(self.problem, self.controller.get(), seed)
        self.shown = 0
        self.actions.delete(0, "end")
        self.refresh()
        self.say(f"Starting {self.controller.get()}: its constructor is running...")
        self.in_background(self.run.start, self.started)

    def started(self):
        if self.run.ready:
            self.say("Ready: Step, Play or To end.")

    # ------------------------------------------------ playing

    def can_go(self):
        if self.worker or not self.run or not self.run.ready:
            return False
        if self.run.over:
            self.stop()
            return False
        return True

    def step(self):
        self.stop()
        if self.can_go():
            self.in_background(self.run.advance, self.animate_last)

    def toggle(self):
        if self.playing or self.hurrying:
            self.stop()
            if self.run:
                self.go_to(len(self.run.history) - 1)
            return
        self.stop()             # a Step may still be moving on the map: end it before Play starts its own
        if self.can_go():
            self.playing = True
            self.play_button.configure(text="Pause")
            self.in_background(self.run.advance, self.animate_last)

    def to_end(self):
        self.stop()
        if self.can_go():
            self.hurrying = True
            self.play_button.configure(text="Pause")
            run = self.run
            self.in_background(lambda: self.hurry(run), self.show_last)

    def hurry(self, run):
        """In the worker: the rest of the run, until it ends or the window stops it."""
        while not run.over and self.hurrying and not run.cancelled:
            run.advance()

    def stop(self):
        self.playing = self.hurrying = False
        self.play_button.configure(text="Play")
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None

    def animate_last(self):
        """Moves the trucks and ferries from the state before the last action to the state after it."""
        last = len(self.run.history) - 1
        jump = self.run.history[last][1].endswith("back to the start") or "goal reward" in self.run.history[last][1]
        if jump or last == 0:
            self.show_last()
        else:
            self.animate(last, time.perf_counter())

    def animate(self, line, began):
        fraction = (time.perf_counter() - began) * 1000 / SPEEDS[self.speed.get()]
        if fraction < 1:
            self.view.show(self.run.history[line - 1][0], self.run.history[line][0], fraction)
            self.timer = self.after(FRAME_MS, self.animate, line, began)
            return
        self.timer = None
        self.show_last()

    def show_last(self):
        self.go_to(len(self.run.history) - 1)
        if self.run.over:
            self.ended()
        elif self.playing:
            self.in_background(self.run.advance, self.animate_last)
        else:
            self.stop()

    def ended(self):
        self.stop()
        engine = self.run.engine
        if self.run.error:
            lines = self.run.error.strip().splitlines()
            if len(lines) > 1:
                print(self.run.error)
            if "NotImplementedError" in self.run.error:
                lines.append("Your controller is not written yet: choose_next_action raises NotImplementedError."
                             " Choose ex3_random.py to watch a random controller.")
            self.say("\n".join(lines[-ERROR_LINES:]), RED)
            return
        self.finished.append(engine.total_reward)
        mean = sum(self.finished) / len(self.finished)
        self.say(f"Run over, seed {self.run.seed}: total reward {engine.total_reward:g}. Runs finished here:"
                 f" {len(self.finished)}, average {mean:.2f}. Next seed starts the next run.")

    # ------------------------------------------------ the worker and the list

    def in_background(self, job, then):
        """Runs the job in a worker thread, so that the window never waits for the controller."""
        run = self.run

        def target():
            try:
                job()
            except Exception:
                run.error = run.error or traceback.format_exc()

        self.worker = threading.Thread(target=target, daemon=True)
        self.worker.start()
        self.wait_for(self.worker, run, then, time.perf_counter())

    def wait_for(self, worker, run, then, began):
        self.poll = None
        if run is not self.run:
            return      # another run started meanwhile; nobody looks at this one
        self.refresh()
        if worker.is_alive():
            if run.ready and not self.hurrying and time.perf_counter() - began > 1:     # To end draws when it stops
                self.thinking = True
                self.say(f"The controller is thinking... {time.perf_counter() - began:.0f} s")
            self.poll = self.after(50, self.wait_for, worker, run, then, began)
            return
        self.worker = None
        if self.thinking:
            self.thinking = False
            self.say("")
        if run.error:
            self.go_to(len(run.history) - 1)
            self.ended()
            return
        then()

    def refresh(self):
        """Adds the new lines to the list and writes the progress of the run."""
        if not self.run:
            return
        history, engine = self.run.history, self.run.engine
        first = self.actions.size()
        texts = [text for _, text in history[first:]]        # one call: Tk calls are slow while the worker runs
        if texts:
            self.actions.insert("end", *texts)
        for i, text in enumerate(texts, first):
            if "ILLEGAL" in text or "died" in text:
                self.actions.itemconfigure(i, foreground=RED)
            elif "delivered" in text:
                self.actions.itemconfigure(i, foreground=DELIVERED)
        self.progress.configure(text=f"Steps used {engine.game.horizon - engine.steps_left} of {engine.game.horizon},"
                                     f" left {engine.steps_left}\nTotal reward {engine.total_reward:g},"
                                     f" last reward {engine.last_reward:g}")

    def go_to(self, line):
        self.shown = max(0, min(line, len(self.run.history) - 1))
        self.view.show(self.run.history[self.shown][0])
        self.actions.selection_clear(0, "end")
        self.actions.selection_set(self.shown)
        self.actions.see(self.shown)

    def clicked(self, event):
        chosen = self.actions.curselection()
        if chosen and self.run:
            self.stop()
            self.go_to(chosen[0])


def describe(problem):
    """The rewards and the hidden numbers of a problem, for the side of the window."""
    lines = [f"goal reward {problem['goal_reward']:g}", "", "HIDDEN from the controller", "package rewards:"]
    lines += [f"  {p}: {list(rewards)}" for p, rewards in sorted(problem["packages_reward"].items())]
    lines.append("trucks: success, death")
    lines += [f"  T{t}: {problem['truck_success_prob'][t]:g}, {problem['truck_death_prob'][t]:g}"
              for t in sorted(problem["Trucks"])]
    if problem["Ferries"]:
        lines.append("ferries: success")
        lines += [f"  F{f}: {problem['ferry_success_prob'][f]:g}" for f in sorted(problem["Ferries"])]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("problem", nargs="?", default="p1_h600_easy", help="a problem name; see ex3_check.py --list")
    parser.add_argument("--make", nargs="+", metavar="PART", help="a problem built from its parts:"
                                                                  " map reward_type horizon [level]")
    parser.add_argument("--controller", default=CONTROLLERS[0], help="the file with the Controller")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    name = ex3_check.made(args.make) if args.make else args.problem
    if name not in ex3_check.PROBLEMS:
        raise SystemExit(f"unknown problem {name!r}; see python ex3_check.py --list")
    Viewer(name, args.controller, args.seed).mainloop()


if __name__ == "__main__":
    main()
