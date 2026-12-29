"""Local self-checker of Assignment 3.

A problem is built from four parts (see make_problem):

    problem = make_problem("x4", "reset", 150, "hard")
                           map   reward type  horizon  level

    map          one of the 17 maps of Assignment 1 (MAPS)
    reward type  "balanced", "goal" or "reset": the package rewards and the goal reward (PACKAGE_TYPES, rewards)
    horizon      the number of steps, any positive integer
    level        "easy", "medium", "tough" or "hard": the success and death probabilities (LEVELS)

This file holds the hidden numbers, because the engine needs them in order to run. Your controller does
not get them and must not use them: it must not read this file, contain these numbers or recognize a
problem. Breaking this rule gives a grade of 0 for the assignment (see the PDF).

The 60 course problems are built this way (COURSE); course_problems() returns them, name -> problem.
A course problem is named <map>_h<horizon>_<level>.

Every problem is run as in grading. Each seed runs in its own process and gets 0.5 * horizon + 20
seconds, the constructor included. A run cut at the time limit, or one that stopped on an error,
counts 0. If 9 of the 30 runs are cut, the result on the problem is 0 (TIMEOUT). The result is the
average reward over the seeds, and a course problem is passed when the result is at least its
baseline (BASELINE, set from solutions we wrote). Grading runs the same way, on 30 other seeds.

    python ex3_check.py                         a short test: the problems of SHORT_TEST
    python ex3_check.py --all                   the long test: the 60 course problems, with the baselines
    python ex3_check.py example x4_h500_hard    problems by name
    python ex3_check.py x4 reset                the course problems that fit every word: a map, a horizon
                                                (h500), a level or a reward type
    python ex3_check.py --make x4 reset 150 hard    a problem built from its four parts (no baseline)
    python ex3_check.py --list                  the course problems, each with its reward type, time limit
                                                and baseline
    python ex3_check.py --controller ex3_random.py --seeds 10
    python ex3_check.py --limit 60              another time limit, in seconds for each run

To run a problem of your own, add it to PROBLEMS (below the course problems); grading does not use it.
"""
import argparse
import statistics

import ext_logistics

SEEDS = 30
SHORT_TEST = ("example", "p1_h600_easy", "x4_h700_medium", "x8_h700_medium")
REWARD_TYPES = ("balanced", "goal", "reset")


def time_limit(problem):
    """The seconds one run gets, the constructor included."""
    return 0.5 * problem["horizon"] + 20


def timeout_cut(seeds):
    """This many runs cut at the time limit make the result on a problem 0: 30% of the seeds, rounded up."""
    return -(-3 * seeds // 10)


# ---------------------------------------------------------------- building problems

def make_problem(map_name, reward_type, horizon, level="medium"):
    """A problem on a map of Assignment 1, as the engine takes it.

    map_name     a key of MAPS, for example "x4"
    reward_type  "balanced", "goal" or "reset": sets the rewards (see PACKAGE_TYPES and rewards)
    horizon      the number of steps, any positive integer
    level        "easy", "medium", "tough" or "hard": sets the probabilities (see LEVELS)
    """
    for value, allowed, what in ((map_name, MAPS, "map"), (reward_type, REWARD_TYPES, "reward type"),
                                 (level, LEVELS, "level")):
        if value not in allowed:
            raise ValueError(f"unknown {what} {value!r}; choose from: {', '.join(allowed)}")
    if type(horizon) is not int or horizon < 1:
        raise ValueError(f"the horizon must be a positive integer, not {horizon!r}")
    base, level = MAPS[map_name], LEVELS[level]
    trucks, ferries = base["Trucks"], base["Ferries"]
    packages_reward, goal_reward = rewards(map_name, reward_type)
    # the truck with the best success also has the highest death probability: the reliable truck is the risky one
    return dict(base, truck_success_prob=spread(trucks, *level["success"]),
                truck_death_prob=spread(trucks, *level["death"]),
                ferry_success_prob=spread(ferries, *level["success"]),
                packages_reward=packages_reward, goal_reward=goal_reward, horizon=horizon)


def course_problems():
    """The 60 course problems, name -> problem."""
    return {name: make_problem(map_name, reward_type, int(horizon[1:]), level)
            for name, (map_name, reward_type, horizon, level) in COURSE_WORDS.items()}


# The levels, from easy to hard: the range of the success probabilities of the trucks and the ferries,
# and the range of the death probabilities of the trucks. Inside a level the trucks get different
# values, and so do the ferries (see spread).
LEVELS = {
    "easy": {"success": (0.90, 0.95), "death": (0.05, 0.08)},
    "medium": {"success": (0.83, 0.88), "death": (0.08, 0.12)},
    "tough": {"success": (0.76, 0.81), "death": (0.12, 0.16)},
    "hard": {"success": (0.70, 0.75), "death": (0.16, 0.20)},
}


def spread(ids, low, high):
    """Fixed, different values from high down to low, in the order of the IDs."""
    ids = sorted(ids)
    step = (high - low) / max(1, len(ids) - 1)
    return {i: round(high - k * step, 3) for k, i in enumerate(ids)}


# The package types: the list that the reward of a delivery is drawn from. No reward is negative.
PACKAGE_TYPES = {
    "cheap": [1, 3],
    "small": [1, 2, 3, 4],
    "fixed": [5],
    "regular": [1, 5, 9],
    "wide": [2, 4, 6, 8, 10],
    "steady": [20, 40],
    "risky": [10, 50],
    "gamble": [1, 100],
}

# The three reward types. In each, the package types take turns over the packages of the map and the
# goal rewards take turns over the maps, so the goal reward is sometimes worth more and sometimes less:
#   balanced  everyday packages, goal reward 3, 5 or 8 for each package: finishing rounds is the best play;
#   goal      cheap packages, goal reward 100, 200 or 50: a round left unfinished is worth little;
#   reset     one expensive package among cheap ones, goal reward 0 or 5: deliver that package, RESET, repeat.
PACKAGES_OF = {"balanced": ("regular", "small", "wide", "cheap", "fixed"), "goal": ("cheap", "small"),
               "reset": ("cheap", "small")}
GOAL_OF = {"balanced": (5, 3, 8), "goal": (100, 200, 50), "reset": (0, 5)}       # balanced: for each package
EXPENSIVE_TYPES = ("risky", "gamble", "steady")

# The expensive package of the type "reset" on each map: the package that is cheapest to deliver alone.
EXPENSIVE_PACKAGE = {"p1": 31, "p3": 30, "x1": 33, "x2": 30, "x3": 30, "x4": 30, "x5": 34, "x6": 33, "x7": 30,
                     "x8": 30, "y1": 304, "y2": 30, "y3": 30, "y4": 30, "y5": 30, "y6": 300, "y7": 30}


def rewards(map_name, reward_type):
    """packages_reward and goal_reward of a map for a reward type. They are fixed by the map and the
    place of each package, so a problem is the same in every run."""
    packages = sorted(MAPS[map_name]["Packages"])
    turn = list(MAPS).index(map_name)
    kinds, goals = PACKAGES_OF[reward_type], GOAL_OF[reward_type]
    types = {p: kinds[(i + turn) % len(kinds)] for i, p in enumerate(packages)}
    goal = goals[turn % len(goals)]
    if reward_type == "balanced":
        goal *= len(packages)
    if reward_type == "reset":
        types[EXPENSIVE_PACKAGE[map_name]] = EXPENSIVE_TYPES[turn % len(EXPENSIVE_TYPES)]
    return {p: list(PACKAGE_TYPES[name]) for p, name in types.items()}, goal


# ---------------------------------------------------------------- the problems

# The example of the assignment PDF, with rewards of its own.
EXAMPLE = {
    "Locations": 6,
    "Roads": {(0, 1), (1, 2), (3, 4), (4, 5)},
    "Ports": {2, 3},
    "Trucks": {10: (0, 10), 11: (5, 6)},
    "Ferries": {20: (2, (2, 3), 1)},
    "Packages": {30: (0, 7, 5), 31: (1, 4, 2), 32: (4, 5, 0)},
    "truck_success_prob": {10: 0.9, 11: 0.8},
    "truck_death_prob": {10: 0.02, 11: 0.05},
    "ferry_success_prob": {20: 0.85},
    "packages_reward": {30: [4, 6, 8], 31: [2, 3, 4], 32: [5, 7, 9]},
    "goal_reward": 30,
    "horizon": 120,
}

# The maps of Assignment 1: its sets X and Y.
MAPS = {
    "p1": {"Locations": 6, "Roads": {(0, 1), (1, 2), (3, 4), (4, 5)}, "Ports": {2, 3},
           "Trucks": {10: (0, 10), 11: (5, 6)}, "Ferries": {20: (2, (2, 3), 1)},
           "Packages": {30: (0, 7, 5), 31: (1, 4, 2), 32: (4, 5, 0)}},
    "p3": {"Locations": 9, "Roads": {(0, 1), (0, 3), (0, 5), (0, 7), (1, 2), (3, 4), (5, 6), (7, 8)}, "Ports": set(),
           "Trucks": {10: (2, 2), 11: (4, 2)}, "Ferries": {},
           "Packages": {30: (2, 1, 8), 31: (2, 1, 6), 32: (4, 1, 6), 33: (4, 1, 8)}},
    "x1": {"Locations": 8, "Roads": {(0, 1), (1, 2), (3, 4), (4, 5), (6, 7)}, "Ports": {0, 2, 3, 5, 6, 7},
           "Trucks": {10: (7, 8), 11: (4, 3)},
           "Ferries": {20: (2, (2, 3), 1), 21: (6, (5, 6), 1), 22: (7, (7, 0), 1)},
           "Packages": {30: (2, 7, 6), 31: (3, 7, 1), 32: (2, 3, 7), 33: (2, 3, 4)}},
    "x2": {"Locations": 11, "Roads": {(0, 1), (0, 3), (0, 5), (0, 7), (0, 9), (1, 2), (3, 4), (5, 6), (7, 8), (9, 10)},
           "Ports": set(), "Trucks": {10: (2, 3), 11: (4, 3)}, "Ferries": {},
           "Packages": {30: (2, 1, 6), 31: (2, 1, 8), 32: (2, 1, 10), 33: (4, 1, 6), 34: (4, 1, 8), 35: (4, 1, 10)}},
    "x3": {"Locations": 8, "Roads": {(0, 1), (2, 3), (4, 5), (6, 7)}, "Ports": {0, 1, 2, 3, 4, 5, 6, 7},
           "Trucks": {10: (0, 5), 11: (2, 5), 12: (4, 5)},
           "Ferries": {20: (1, (1, 2), 1), 21: (3, (3, 4), 1), 22: (5, (5, 6), 1), 23: (7, (7, 0), 1)},
           "Packages": {30: (0, 5, 4), 31: (2, 5, 6), 32: (4, 5, 0)}},
    "x4": {"Locations": 17, "Roads": {(0, 1), (0, 4), (0, 7), (0, 10), (1, 2), (2, 3), (4, 5), (5, 6), (7, 8), (8, 9),
                                      (10, 11), (11, 12), (13, 14), (15, 16)},
           "Ports": {0, 13, 14, 15}, "Trucks": {10: (3, 4), 11: (6, 4), 12: (9, 4), 13: (12, 4)},
           "Ferries": {20: (0, (0, 13), 1), 21: (14, (14, 15), 1)},
           "Packages": {30: (3, 1, 16), 31: (6, 1, 16), 32: (9, 1, 16), 33: (12, 1, 16)}},
    "x5": {"Locations": 9, "Roads": {(0, 1), (0, 3), (1, 2), (1, 4), (2, 5), (3, 4), (3, 6), (4, 5), (4, 7), (5, 8),
                                     (6, 7), (7, 8)},
           "Ports": set(), "Trucks": {10: (0, 1), 11: (8, 1)}, "Ferries": {},
           "Packages": {30: (0, 1, 8), 31: (8, 1, 0), 32: (2, 1, 6), 33: (6, 1, 2), 34: (1, 1, 7), 35: (7, 1, 1)}},
    "x6": {"Locations": 11, "Roads": {(0, 1), (1, 2), (2, 3), (3, 6), (3, 7), (4, 5), (5, 6), (7, 8), (8, 9), (9, 10)},
           "Ports": set(), "Trucks": {10: (0, 1), 11: (4, 1), 12: (3, 4)}, "Ferries": {},
           "Packages": {30: (0, 1, 10), 31: (4, 1, 10), 32: (3, 2, 10), 33: (7, 1, 9), 34: (1, 1, 10)}},
    "x7": {"Locations": 6, "Roads": {(0, 1), (2, 3), (4, 5)}, "Ports": {1, 2, 3, 4},
           "Trucks": {10: (0, 4), 11: (0, 4), 12: (0, 4)}, "Ferries": {20: (1, (1, 2), 1), 21: (3, (3, 4), 1)},
           "Packages": {30: (0, 4, 5), 31: (0, 4, 5), 32: (0, 4, 5)}},
    "x8": {"Locations": 5, "Roads": {(0, 1), (1, 2), (2, 3), (3, 4)}, "Ports": set(), "Trucks": {10: (0, 3)},
           "Ferries": {},
           "Packages": {30: (0, 3, 4), 31: (0, 2, 4), 32: (0, 2, 4), 33: (0, 1, 4), 34: (0, 1, 4), 35: (0, 1, 4),
                        36: (0, 1, 4), 37: (0, 1, 4)}},
    "y1": {"Locations": 21, "Roads": {(0, 1), (0, 3), (0, 5), (0, 7), (0, 9), (1, 2), (3, 4), (5, 6), (7, 8), (9, 10),
                                      (11, 12), (11, 15), (11, 18), (12, 13), (13, 14), (15, 16), (16, 17), (18, 19),
                                      (19, 20)},
           "Ports": set(), "Trucks": {10: (2, 3), 11: (4, 3), 12: (14, 2), 13: (17, 2), 14: (20, 2)}, "Ferries": {},
           "Packages": {300: (2, 1, 6), 301: (2, 1, 8), 302: (4, 1, 8), 303: (4, 1, 10), 304: (14, 1, 12),
                        305: (13, 1, 11), 306: (12, 1, 14), 307: (17, 1, 15), 308: (16, 1, 11), 309: (20, 1, 18),
                        310: (19, 1, 11)}},
    "y2": {"Locations": 12, "Roads": set(), "Ports": {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11},
           "Trucks": {10: (1, 3), 11: (3, 3), 12: (5, 3)},
           "Ferries": {20: (0, (0, 1, 2), 1), 21: (2, (2, 3, 4), 1), 22: (4, (0, 4, 5), 1), 23: (0, (0, 6), 1),
                       24: (1, (1, 7), 1), 25: (2, (2, 8), 1), 26: (3, (3, 9), 1), 27: (4, (4, 10), 1),
                       28: (5, (5, 11), 1)},
           "Packages": {30: (1, 2, 3), 31: (3, 2, 5), 32: (5, 2, 1), 33: (1, 1, 5), 34: (3, 1, 1)}},
    "y3": {"Locations": 65,
           "Roads": {(0, 4), (0, 6), (0, 20), (1, 8), (1, 10), (1, 34), (1, 35), (2, 12), (2, 14), (2, 49), (2, 50),
                     (3, 16), (3, 18), (3, 64), (4, 5), (6, 7), (8, 9), (10, 11), (12, 13), (14, 15), (16, 17),
                     (18, 19), (20, 21), (21, 22), (22, 23), (23, 24), (24, 25), (25, 26), (26, 27), (27, 28),
                     (28, 29), (29, 30), (30, 31), (31, 32), (32, 33), (33, 34), (35, 36), (36, 37), (37, 38),
                     (38, 39), (39, 40), (40, 41), (41, 42), (42, 43), (43, 44), (44, 45), (45, 46), (46, 47),
                     (47, 48), (48, 49), (50, 51), (51, 52), (52, 53), (53, 54), (54, 55), (55, 56), (56, 57),
                     (57, 58), (58, 59), (59, 60), (60, 61), (61, 62), (62, 63), (63, 64)},
           "Ports": set(), "Trucks": {10: (5, 3), 11: (9, 3), 12: (13, 3)}, "Ferries": {},
           "Packages": {30: (5, 1, 11), 31: (9, 1, 15), 32: (13, 1, 19), 33: (5, 1, 19), 34: (9, 1, 19),
                        35: (5, 1, 15)}},
    "y4": {"Locations": 17, "Roads": {(1, 9), (2, 11), (3, 13), (4, 15), (5, 10), (6, 12), (7, 14), (8, 16), (9, 10),
                                      (11, 12), (13, 14), (15, 16)},
           "Ports": {0, 1, 2, 3, 4}, "Trucks": {10: (1, 4), 11: (4, 4), 12: (2, 4)},
           "Ferries": {20: (1, (0, 1, 2, 3, 4), 1), 21: (4, (0, 1, 2, 3, 4), 1)},
           "Packages": {30: (5, 2, 6), 31: (6, 2, 7), 32: (7, 2, 8), 33: (8, 2, 5), 34: (6, 2, 5), 35: (8, 2, 7)}},
    "y5": {"Locations": 10, "Roads": {(0, 1), (2, 3), (4, 5), (6, 7), (8, 9)}, "Ports": {0, 1, 2, 3, 4, 5, 6, 7, 8, 9},
           "Trucks": {10: (0, 5), 11: (2, 5), 12: (4, 5)},
           "Ferries": {20: (1, (1, 2), 1), 21: (3, (3, 4), 1), 22: (5, (5, 6), 1), 23: (7, (7, 8), 1),
                       24: (9, (0, 9), 1)},
           "Packages": {30: (0, 5, 4), 31: (2, 5, 6), 32: (4, 5, 8)}},
    "y6": {"Locations": 7, "Roads": {(1, 2), (3, 4), (5, 6)}, "Ports": {0, 1, 3, 5},
           "Trucks": {10: (0, 3), 11: (0, 3), 12: (2, 3), 13: (4, 3)},
           "Ferries": {200: (0, (0, 1, 3, 5), 1), 201: (0, (0, 1, 3, 5), 1), 202: (0, (0, 1, 3, 5), 1),
                       203: (0, (0, 1, 3, 5), 1)},
           "Packages": {300: (0, 2, 2), 301: (0, 2, 4), 302: (0, 2, 6), 303: (2, 2, 4), 304: (4, 2, 6),
                        305: (6, 2, 2)}},
    "y7": {"Locations": 10, "Roads": {(0, 1), (1, 2), (3, 4), (4, 5), (6, 7), (7, 8), (7, 9)}, "Ports": {0, 2, 3, 5, 6},
           "Trucks": {10: (5, 3), 11: (2, 4), 12: (5, 4)}, "Ferries": {20: (0, (0, 2, 3), 1), 21: (5, (5, 6), 2)},
           "Packages": {30: (0, 3, 1), 31: (2, 4, 6), 32: (2, 2, 6), 33: (4, 2, 9), 34: (7, 2, 9), 35: (2, 2, 7)}},
}

# The course problems: map, reward type, horizon, level. There are 20 of each reward type, 10 of each
# horizon (300 to 800) and 15 of each level, and every map appears 3 or 4 times (y3 twice).
COURSE = (
    ("p1", "goal", 400, "hard"), ("p1", "reset", 500, "tough"), ("p1", "balanced", 600, "easy"),
    ("p3", "reset", 500, "medium"), ("p3", "goal", 600, "easy"), ("p3", "goal", 700, "tough"),
    ("p3", "balanced", 800, "tough"), ("x1", "balanced", 400, "easy"), ("x1", "goal", 500, "tough"),
    ("x1", "reset", 800, "hard"), ("x2", "balanced", 400, "tough"), ("x2", "balanced", 500, "hard"),
    ("x2", "balanced", 700, "tough"), ("x2", "goal", 800, "medium"), ("x3", "balanced", 300, "easy"),
    ("x3", "reset", 600, "medium"), ("x3", "goal", 700, "tough"), ("x4", "goal", 300, "hard"),
    ("x4", "reset", 500, "hard"), ("x4", "reset", 600, "easy"), ("x4", "goal", 700, "medium"),
    ("x5", "balanced", 300, "medium"), ("x5", "goal", 400, "easy"), ("x5", "balanced", 500, "hard"),
    ("x5", "reset", 600, "tough"), ("x6", "reset", 300, "tough"), ("x6", "balanced", 700, "medium"),
    ("x6", "goal", 800, "easy"), ("x7", "goal", 300, "hard"), ("x7", "goal", 400, "medium"),
    ("x7", "balanced", 500, "medium"), ("x7", "reset", 800, "hard"), ("x8", "goal", 400, "easy"),
    ("x8", "reset", 600, "tough"), ("x8", "reset", 700, "medium"), ("x8", "balanced", 800, "hard"),
    ("y1", "balanced", 300, "easy"), ("y1", "goal", 500, "easy"), ("y1", "reset", 600, "medium"),
    ("y1", "reset", 700, "easy"), ("y2", "balanced", 300, "tough"), ("y2", "goal", 500, "tough"),
    ("y2", "reset", 600, "hard"), ("y2", "balanced", 700, "hard"), ("y3", "reset", 300, "easy"),
    ("y3", "reset", 400, "medium"), ("y4", "balanced", 400, "medium"), ("y4", "reset", 400, "hard"),
    ("y4", "goal", 800, "easy"), ("y5", "reset", 600, "hard"), ("y5", "balanced", 700, "easy"),
    ("y5", "goal", 700, "medium"), ("y5", "goal", 800, "tough"), ("y6", "balanced", 300, "medium"),
    ("y6", "goal", 400, "hard"), ("y6", "reset", 600, "tough"), ("y7", "balanced", 300, "hard"),
    ("y7", "goal", 500, "easy"), ("y7", "reset", 800, "medium"), ("y7", "balanced", 800, "tough"),
)
COURSE_WORDS = {f"{m}_h{h}_{level}": (m, reward_type, f"h{h}", level) for m, reward_type, h, level in COURSE}
assert len(COURSE_WORDS) == len(COURSE), "two course problems have the same name"

# The baseline of every course problem, set from solutions we wrote, which had to learn the hidden
# numbers too, measured as this checker measures. The baseline of y4_h800_easy is still XXXX: it will be
# published soon.
BASELINE = {
    "p1_h400_hard": 111.6, "p1_h500_tough": 705.4, "p1_h600_easy": 322.5, "p3_h500_medium": 876.7,
    "p3_h600_easy": 2813.4, "p3_h700_tough": 1601.5, "p3_h800_tough": 270.6, "x1_h400_easy": 174.6,
    "x1_h500_tough": 67.7, "x1_h800_hard": 277.7, "x2_h400_tough": 119.1, "x2_h500_hard": 84.1,
    "x2_h700_tough": 215.8, "x2_h800_medium": 860.7, "x3_h300_easy": 100, "x3_h600_medium": 805,
    "x3_h700_tough": 1074.1, "x4_h300_hard": 24.1, "x4_h500_hard": 72, "x4_h600_easy": 393.6,
    "x4_h700_medium": 370.6, "x5_h300_medium": 116.4, "x5_h400_easy": 442.9, "x5_h500_hard": 90.8,
    "x5_h600_tough": 635.8, "x6_h300_tough": 540.9, "x6_h700_medium": 239.7, "x6_h800_easy": 1804.1,
    "x7_h300_hard": 31.5, "x7_h400_medium": 178.7, "x7_h500_medium": 145, "x7_h800_hard": 308.7,
    "x8_h400_easy": 148.4, "x8_h600_tough": 436.5, "x8_h700_medium": 684.3, "x8_h800_hard": 154.7,
    "y1_h300_easy": 178, "y1_h500_easy": 829.7, "y1_h600_medium": 1610.1, "y1_h700_easy": 2046.9,
    "y2_h300_tough": 167.4, "y2_h500_tough": 279.6, "y2_h600_hard": 416.1, "y2_h700_hard": 292.8,
    "y3_h300_easy": 46.1, "y3_h400_medium": 20.2, "y4_h400_medium": 32.8, "y4_h400_hard": 41.6,
    "y5_h600_hard": 315.2, "y5_h700_easy": 378.6, "y5_h700_medium": 448.2, "y5_h800_tough": 327.1,
    "y6_h300_medium": 145.7, "y6_h400_hard": 89, "y6_h600_tough": 644.1, "y7_h300_hard": 35.8,
    "y7_h500_easy": 721.4, "y7_h800_medium": 1643.3, "y7_h800_tough": 145.7,
}

PROBLEMS = {"example": EXAMPLE, **course_problems()}


# ---------------------------------------------------------------- running a controller

def select(words):
    """The names of the problems that the words choose: problem names, and words that a course problem
    must all fit (a map, a horizon such as h500, a level, a reward type)."""
    names = [word for word in words if word in PROBLEMS]
    wanted = set(words) - set(names)
    unknown = wanted - {word for fits in COURSE_WORDS.values() for word in fits}
    if unknown:
        raise SystemExit(f"unknown problem, map, horizon, level or reward type: {' '.join(sorted(unknown))};"
                         " see --list")
    if wanted:
        names += [name for name, fits in COURSE_WORDS.items() if wanted <= set(fits)]
    return list(dict.fromkeys(names))


def reward_type_of(name):
    if name in COURSE_WORDS:
        return COURSE_WORDS[name][1]
    return name.split()[2] if name.startswith("made ") else "own rewards"


def check(name, controller, seeds, limit=None):
    """Run the controller on one problem as in grading and print the result. Returns the runs made, the
    runs that failed, and whether the result reached the baseline (None for a problem without one)."""
    problem = PROBLEMS[name]
    limit = limit or time_limit(problem)
    results = []
    for seed in range(seeds):
        results.append(ext_logistics.run(problem, controller, seed, limit))
        if sum(r.status == "timeout" for r in results) >= timeout_cut(seeds):
            break                                       # the result is 0 already
    bad = [(seed, r) for seed, r in enumerate(results) if r.status != "ok"]
    cut = sum(r.status == "timeout" for r in results)
    totals = [r.reward if r.status == "ok" else 0 for r in results]
    if cut >= timeout_cut(seeds):
        result, text = 0.0, f"result 0, TIMEOUT: {cut} of {len(results)} runs passed the time limit"
    else:
        result = statistics.mean(totals)
        text = f"result {result:.2f} over {seeds} seeds (min {min(totals)}, max {max(totals)}), {len(bad)} failed"
    passed = result >= BASELINE[name] if name in BASELINE else None
    if passed is not None:
        text += f"; baseline {BASELINE[name]:g}: {'PASSED' if passed else 'below'}"
    elif name in COURSE_WORDS:
        text += "; baseline XXXX (will be published soon)"
    print(f"[{name}, {reward_type_of(name)}, limit {limit:g} s] {text}")
    for seed, r in bad[:1]:
        print(f"    seed {seed}: {r.status} after {r.steps} steps, action {r.action!r}\n"
              f"    state {r.state}\n    {r.error}")
        if r.status == "illegal":
            print("    AN ILLEGAL ACTION GIVES A GRADE OF 0 FOR THE WHOLE ASSIGNMENT")
    return len(results), len(bad), passed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("problems", nargs="*", help="problem names, or words that choose course problems; see above")
    parser.add_argument("--all", action="store_true", help="the long test: the 60 course problems")
    parser.add_argument("--make", nargs="+", metavar="PART",
                        help="run a problem built from its parts: map reward_type horizon [level]")
    parser.add_argument("--list", action="store_true", help="print the chosen problems (all the course problems"
                                                            " when none is chosen) and stop")
    parser.add_argument("--controller", default="ex3.py", help="the file with your Controller")
    parser.add_argument("--seeds", type=int, default=SEEDS)
    parser.add_argument("--limit", type=float, help="seconds for each run; the default is 0.5 * horizon + 20")
    args = parser.parse_args()
    if args.make:
        names = [made(args.make)]
    elif args.all or (args.list and not args.problems):
        names = list(COURSE_WORDS)
    else:
        names = select(args.problems or SHORT_TEST)
    if args.list:
        for name in names:
            baseline = f"baseline {BASELINE.get(name, 'XXXX')}" if name in COURSE_WORDS else ""
            print(f"{name:16} {reward_type_of(name):11} limit {time_limit(PROBLEMS[name]):3g} s   {baseline}")
        return
    outcomes = [check(name, args.controller, args.seeds, args.limit) for name in names]
    passes = [passed for _, _, passed in outcomes if passed is not None]
    summary = (f"{len(names)} problems, {sum(runs for runs, _, _ in outcomes)} runs,"
               f" {sum(failed for _, failed, _ in outcomes)} failed")
    if passes:
        summary += f"; baseline reached on {sum(passes)} of {len(passes)} course problems"
        if args.seeds != SEEDS or args.limit:
            summary += " (not as in grading: other seeds or time limit)"
    print(summary)


def made(parts):
    """Add the problem built from the parts of --make to PROBLEMS and return its name."""
    if len(parts) not in (3, 4) or not parts[2].isdigit():
        raise SystemExit("--make takes map reward_type horizon [level], for example: --make x4 reset 150 hard")
    try:
        problem = make_problem(parts[0], parts[1], int(parts[2]), *parts[3:])
    except ValueError as error:
        raise SystemExit(f"--make: {error}")
    name = "made " + " ".join(parts)
    PROBLEMS[name] = problem
    return name


if __name__ == "__main__":
    main()
