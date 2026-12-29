"""Engine of Assignment 3: Island Logistics with a hidden model.

The world is that of Assignment 2. What changed is who knows what: Game holds only what a controller
may know, and the probabilities and the package rewards are in Hidden, which only the engine holds.

The heart is one pure transition, step(game, hidden, state, action, rng) -> (reward, next_state).
Engine wraps it for one run. A controller never gets the engine: it gets a read-only Game,
and run() keeps the controller in its own process and sends it only the public part of the problem,
so the engine, its random generator and the hidden numbers do not exist in what the controller gets.
"""
import importlib.util
import multiprocessing
import os
import re
import signal
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

# Steps each action takes. Every action not listed takes 1.
STEP_COST = {"RESET": 5}

ARITY = {"DRIVE": 3, "LOAD": 2, "UNLOAD": 2, "BOARD": 2, "SAIL": 3, "DISEMBARK": 2, "RESCUE": 3}
NUMBER = "(?:0|-?[1-9][0-9]{0,17})"     # as str(int) writes it, so IDs cannot change
ACTION = re.compile(rf"({'|'.join(ARITY)})\{{({NUMBER}(?:,{NUMBER})*)\}}")
PUBLIC_KEYS = ("Locations", "Roads", "Ports", "Trucks", "Ferries", "Packages", "goal_reward", "horizon")
HIDDEN_KEYS = ("truck_success_prob", "truck_death_prob", "ferry_success_prob", "packages_reward")
START_TIMEOUT = 60                      # seconds for the controller process to start, not counted
MAX_REPLY = 1 << 16                     # bytes the controller process may send in one reply
GRACE = 1.0                             # seconds to finish a reply that started before the deadline


class IllegalAction(Exception):
    """The action string is malformed, or its preconditions do not hold in the state."""


def parse_action(action):
    """'DRIVE{10,1,2}' -> ('DRIVE', (10, 1, 2)); 'RESET' -> ('RESET', ()). No spaces are allowed."""
    if action == "RESET":
        return "RESET", ()
    match = ACTION.fullmatch(action) if isinstance(action, str) else None
    if match is None:
        raise IllegalAction(f"bad action format: {action!r:.200}")
    name, args = match[1], tuple(map(int, match[2].split(",")))
    if len(args) != ARITY[name]:
        raise IllegalAction(f"{name} takes {ARITY[name]} numbers: {action!r:.200}")
    return name, args


# ---------------------------------------------------------------- problem information

def _frozen(mapping):
    return MappingProxyType(dict(mapping))


def public_part(problem):
    """The part of a problem that a controller may know. Nothing else is ever sent to its process."""
    return {key: problem[key] for key in PUBLIC_KEYS}


@dataclass(frozen=True, eq=False)
class Game:
    """Everything a controller may know that never changes, read-only, plus three getters for the
    run's progress. The probabilities and the package rewards are not here: they must be learned."""
    locations: int
    roads: frozenset
    neighbors: MappingProxyType
    ports: frozenset
    truck_capacity: MappingProxyType
    ferry_ports: MappingProxyType
    ferry_capacity: MappingProxyType
    package_weight: MappingProxyType
    package_goal: MappingProxyType
    goal_reward: float
    horizon: int
    initial_state: tuple
    _progress: tuple = (0, 0, 0)        # (total reward, last reward, steps left)

    @classmethod
    def from_problem(cls, problem):
        """The public view of a problem. It reads only PUBLIC_KEYS, so a full problem works too."""
        validate_public(problem)
        n = int(problem["Locations"])
        trucks, ferries, packages = problem["Trucks"], problem["Ferries"], problem["Packages"]
        roads = frozenset((int(a), int(b)) for a, b in problem["Roads"])
        neighbors = {l: set() for l in range(n)}
        for a, b in roads:
            neighbors[a].add(b)
            neighbors[b].add(a)
        initial_state = (
            tuple((int(t), ("at", int(l)), 0, True) for t, (l, _) in sorted(trucks.items())),
            tuple((int(f), int(l), 0) for f, (l, _, _) in sorted(ferries.items())),
            tuple((int(p), ("at", int(s))) for p, (s, _, _) in sorted(packages.items())),
            len(packages),
        )
        horizon = int(problem["horizon"])
        return cls(
            locations=n,
            roads=roads,
            neighbors=_frozen({l: frozenset(near) for l, near in neighbors.items()}),
            ports=frozenset(map(int, problem["Ports"])),
            truck_capacity=_frozen({int(t): cap for t, (_, cap) in trucks.items()}),
            ferry_ports=_frozen({int(f): frozenset(map(int, ports)) for f, (_, ports, _) in ferries.items()}),
            ferry_capacity=_frozen({int(f): int(k) for f, (_, _, k) in ferries.items()}),
            package_weight=_frozen({int(p): w for p, (_, w, _) in packages.items()}),
            package_goal=_frozen({int(p): int(g) for p, (_, _, g) in packages.items()}),
            goal_reward=problem["goal_reward"],
            horizon=horizon,
            initial_state=initial_state,
            _progress=(0, 0, horizon),
        )

    def get_total_reward(self):
        return self._progress[0]

    def get_last_reward(self):
        return self._progress[1]

    def get_steps_left(self):
        return self._progress[2]

    def _set_progress(self, total_reward, last_reward, steps_left):
        object.__setattr__(self, "_progress", (total_reward, last_reward, steps_left))


@dataclass(frozen=True, eq=False)
class Hidden:
    """What the engine knows and a controller does not. It exists only inside Engine."""
    truck_success_prob: MappingProxyType
    truck_death_prob: MappingProxyType
    ferry_success_prob: MappingProxyType
    package_rewards: MappingProxyType

    @classmethod
    def from_problem(cls, problem):
        validate_hidden(problem)
        return cls(
            truck_success_prob=_frozen({int(t): float(p) for t, p in problem["truck_success_prob"].items()}),
            truck_death_prob=_frozen({int(t): float(p) for t, p in problem["truck_death_prob"].items()}),
            ferry_success_prob=_frozen({int(f): float(p) for f, p in problem["ferry_success_prob"].items()}),
            package_rewards=_frozen({int(p): tuple(r) for p, r in problem["packages_reward"].items()}),
        )


def _check(ok, message):
    if not ok:
        raise ValueError(f"bad problem: {message}")


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_public(problem):
    """Raise ValueError unless the public part of the problem is one the assignment allows."""
    missing = set(PUBLIC_KEYS) - problem.keys()
    _check(not missing, f"missing {sorted(missing)}")
    n, horizon = problem["Locations"], problem["horizon"]
    places = range(n)
    trucks, ferries, packages = problem["Trucks"], problem["Ferries"], problem["Packages"]
    _check(isinstance(n, int) and isinstance(horizon, int) and n >= 1 and horizon >= 1,
           "Locations and horizon must be positive integers")
    _check(len(packages) >= 1, "there must be at least one package")
    _check(all(a in places and b in places and a != b for a, b in problem["Roads"]), "a road is not between two locations")
    _check(set(problem["Ports"]) <= set(places), "a port is not a location")
    ids = [*trucks, *ferries, *packages]
    _check(len(ids) == len(set(ids)), "IDs of trucks, ferries and packages must be distinct")
    _check(all(l in places and isinstance(cap, int) and cap >= 0 for l, cap in trucks.values()), "bad truck")
    _check(all(l in ports and set(ports) <= set(problem["Ports"]) and k >= 1 for l, ports, k in ferries.values()),
           "bad ferry")
    _check(all(s in places and g in places and s != g and isinstance(w, int) and w > 0
               for s, w, g in packages.values()), "bad package")
    _check(_number(problem["goal_reward"]) and problem["goal_reward"] >= 0, "goal_reward must be a number >= 0")


def validate_hidden(problem):
    """Raise ValueError unless the hidden part fits the public part, which is checked first."""
    validate_public(problem)
    missing = set(HIDDEN_KEYS) - problem.keys()
    _check(not missing, f"missing {sorted(missing)}")
    trucks, ferries, packages = problem["Trucks"], problem["Ferries"], problem["Packages"]
    for key, owners in (("truck_success_prob", trucks), ("truck_death_prob", trucks), ("ferry_success_prob", ferries)):
        probs = problem[key]
        _check(probs.keys() == owners.keys() and all(0 <= p <= 1 for p in probs.values()), f"bad {key}")
    rewards = problem["packages_reward"]
    _check(rewards.keys() == packages.keys()
           and all(len(r) > 0 and all(_number(x) and x > 0 for x in r) for r in rewards.values()),
           "bad packages_reward: each needs a non-empty list of numbers > 0")


# ---------------------------------------------------------------- the transition

class _World:
    """A mutable copy of a state, for one transition."""

    def __init__(self, state):
        trucks_t, ferries_t, packages_t, _ = state
        self.trucks = {t: [loc, load, alive] for t, loc, load, alive in trucks_t}
        self.ferries = {f: [port, aboard] for f, port, aboard in ferries_t}
        self.packages = dict(packages_t)

    def freeze(self):
        return (tuple((t, *truck) for t, truck in sorted(self.trucks.items())),
                tuple((f, *ferry) for f, ferry in sorted(self.ferries.items())),
                tuple(sorted(self.packages.items())),
                len(self.packages))

    def truck(self, t):
        _require(t in self.trucks, f"no truck {t}")
        return self.trucks[t]

    def ferry(self, f):
        _require(f in self.ferries, f"no ferry {f}")
        return self.ferries[f]

    def package(self, p):
        _require(p in self.packages, f"no package {p} (it may be delivered)")
        return self.packages[p]


def _require(ok, message):
    if not ok:
        raise IllegalAction(message)


def _acting_truck(world, t):
    """The truck that acts: it must be alive and standing at a location. Returns it and the location."""
    truck = world.truck(t)
    loc, _, alive = truck
    _require(alive, f"truck {t} is dead")
    _require(loc[0] == "at", f"truck {t} is aboard ferry {loc[1]}")
    return truck, loc[1]


def _succeeds(hidden, t, rng):
    return rng.random() < hidden.truck_success_prob[t]


def _leaves(hidden, truck, t, rng):
    """DRIVE and BOARD: the death check first, then the success check only if the truck survived."""
    if rng.random() < hidden.truck_death_prob[t]:
        truck[2] = False
        return False
    return _succeeds(hidden, t, rng)


def _drive(game, hidden, world, rng, t, l1, l2):
    truck, here = _acting_truck(world, t)
    _require(here == l1, f"truck {t} is at {here}, not {l1}")
    _require(l2 in game.neighbors.get(l1, ()), f"no road between {l1} and {l2}")
    if _leaves(hidden, truck, t, rng):
        truck[0] = ("at", l2)
    return 0


def _board(game, hidden, world, rng, t, f):
    truck, here = _acting_truck(world, t)
    ferry = world.ferry(f)
    _require(ferry[0] == here, f"ferry {f} is docked at {ferry[0]}, truck {t} is at {here}")
    _require(ferry[1] < game.ferry_capacity[f], f"ferry {f} is full")
    if _leaves(hidden, truck, t, rng):
        truck[0] = ("on", f)
        ferry[1] += 1
    return 0


def _disembark(game, hidden, world, rng, t, f):
    truck, ferry = world.truck(t), world.ferry(f)
    _require(truck[0] == ("on", f), f"truck {t} is not aboard ferry {f}")
    _require(truck[2], f"truck {t} is dead")
    if _succeeds(hidden, t, rng):
        truck[0] = ("at", ferry[0])
        ferry[1] -= 1
    return 0


def _load(game, hidden, world, rng, p, t):
    truck, here = _acting_truck(world, t)
    _require(world.package(p) == ("at", here), f"package {p} is not lying at {here}")
    weight = game.package_weight[p]
    _require(truck[1] + weight <= game.truck_capacity[t], f"truck {t} cannot carry package {p}")
    if _succeeds(hidden, t, rng):
        world.packages[p] = ("in", t)
        truck[1] += weight
    return 0


def _unload(game, hidden, world, rng, p, t):
    truck, here = _acting_truck(world, t)
    _require(world.package(p) == ("in", t), f"package {p} is not inside truck {t}")
    if not _succeeds(hidden, t, rng):
        return 0
    truck[1] -= game.package_weight[p]
    if here != game.package_goal[p]:
        world.packages[p] = ("at", here)
        return 0
    del world.packages[p]
    rewards = hidden.package_rewards[p]
    return rewards[int(rng.integers(len(rewards)))]


def _rescue(game, hidden, world, rng, p, d, t):
    dead = world.truck(d)
    _require(not dead[2], f"truck {d} is alive")
    _require(world.package(p) == ("in", d), f"package {p} is not inside truck {d}")
    truck, here = _acting_truck(world, t)
    _require(dead[0] == ("at", here), f"trucks {d} and {t} are not at the same location")
    weight = game.package_weight[p]
    _require(truck[1] + weight <= game.truck_capacity[t], f"truck {t} cannot carry package {p}")
    if _succeeds(hidden, t, rng):
        world.packages[p] = ("in", t)
        dead[1] -= weight
        truck[1] += weight
    return 0


def _sail(game, hidden, world, rng, f, l1, l2):
    ferry = world.ferry(f)
    _require(ferry[0] == l1, f"ferry {f} is docked at {ferry[0]}, not {l1}")
    ports = game.ferry_ports[f]
    _require(l2 in ports and l2 != l1, f"ferry {f} cannot sail from {l1} to {l2}")
    if rng.random() < hidden.ferry_success_prob[f]:
        ferry[0] = l2
    else:
        options = sorted({l1} | (ports - {l2}))
        ferry[0] = options[int(rng.integers(len(options)))]
    return 0


_APPLY = {"DRIVE": _drive, "LOAD": _load, "UNLOAD": _unload, "BOARD": _board,
          "SAIL": _sail, "DISEMBARK": _disembark, "RESCUE": _rescue}


def step(game, hidden, state, action, rng):
    """One transition s, a -> (r, s'). Raises IllegalAction and then changes nothing."""
    name, args = parse_action(action)
    if name == "RESET":
        return 0, game.initial_state
    world = _World(state)
    reward = _APPLY[name](game, hidden, world, rng, *args)
    if not world.packages:
        return reward + game.goal_reward, game.initial_state
    return reward, world.freeze()


class Engine:
    """One run of a problem: the state, the steps left and the rewards so far."""

    def __init__(self, problem, seed):
        self.game = Game.from_problem(problem)
        self._hidden = Hidden.from_problem(problem)
        self._rng = np.random.default_rng(seed)
        self.state = self.game.initial_state
        self.steps_left = self.game.horizon
        self.total_reward = 0
        self.last_reward = 0

    @property
    def done(self):
        return self.steps_left <= 0

    def submit(self, action):
        """Apply one action. Raises IllegalAction, and then the run is unchanged."""
        if self.done:
            raise RuntimeError("the horizon is over")
        reward, self.state = step(self.game, self._hidden, self.state, action, self._rng)
        # RESET is legal with fewer steps left than it takes: the run then ends
        self.steps_left = max(0, self.steps_left - STEP_COST.get(action.split("{", 1)[0], 1))
        self.total_reward += reward
        self.last_reward = reward
        return reward, self.state


# ---------------------------------------------------------------- running a controller

@dataclass
class RunResult:
    status: str             # "ok", "illegal", "exception" or "timeout"
    reward: float
    steps: int              # steps used
    action: object = None   # the action that stopped the run, if any
    state: tuple = None     # the state that action was chosen in
    error: str = ""


class ControllerError(Exception):
    """The controller raised an exception, or its process stopped."""


class ControllerTimeout(Exception):
    """The controller went over the time limit."""


def run(problem, controller_path, seed, time_limit=None, isolated=True):
    """Run the Controller of the file controller_path on the problem, from one seed.

    The time limit covers the constructor and all the choices. With isolated=True (grading)
    the controller runs in its own spawned process and only sees the public part of the problem,
    the state and its progress.
    """
    engine = Engine(problem, seed)
    public = public_part(problem)               # nothing else reaches the controller
    action = None
    try:
        with (_IsolatedController if isolated else _LocalController)(controller_path, public, time_limit) as controller:
            while not engine.done:
                action = controller.choose(engine.state, engine.total_reward, engine.last_reward, engine.steps_left)
                engine.submit(action)
                action = None
        status, error = "ok", ""
    except IllegalAction as e:
        status, error = "illegal", str(e)
    except ControllerTimeout:
        status, error = "timeout", f"over the time limit of {time_limit} seconds"
    except ControllerError as e:
        status, error = "exception", str(e)
    return RunResult(status, engine.total_reward, engine.game.horizon - engine.steps_left, action, engine.state, error)


def _load_controller_class(path):
    spec = importlib.util.spec_from_file_location("student_controller", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module             # dataclasses and pickle look the module up here
    spec.loader.exec_module(module)
    return module.Controller


def _deadline(time_limit):
    return None if time_limit is None else time.monotonic() + time_limit


class _LocalController:
    """The controller in this process: for debugging only. A time limit is checked, not enforced."""

    def __init__(self, path, problem, time_limit):
        self._deadline = _deadline(time_limit)
        self._game = Game.from_problem(problem)
        self._controller = self._call(lambda: _load_controller_class(path)(self._game))

    def choose(self, state, total_reward, last_reward, steps_left):
        self._game._set_progress(total_reward, last_reward, steps_left)
        return self._call(lambda: self._controller.choose_next_action(state))

    def _call(self, function):
        try:
            result = function()
        except Exception:
            raise ControllerError(traceback.format_exc()) from None
        if self._deadline is not None and time.monotonic() > self._deadline:
            raise ControllerTimeout
        return result

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _IsolatedController:
    """The controller in a spawned process. Spawn, not fork, so nothing of this process is copied there.

    The parent never unpickles what the child sends: a reply is raw bytes, one kind byte and text.
    A = an action (or an acknowledgement), N = the controller returned something that is not a str,
    E = an exception in the controller, with its traceback.
    """

    def __init__(self, path, problem, time_limit):
        context = multiprocessing.get_context("spawn")
        self._conn, child_conn = context.Pipe()
        self._process = context.Process(target=_controller_main, args=(child_conn, path, problem), daemon=True)
        self._process.start()
        child_conn.close()
        try:
            self._deadline = _deadline(START_TIMEOUT)
            self._receive()                     # the process started: from here the controller's time runs
            self._deadline = _deadline(time_limit)
            self._receive()                     # the constructor finished
        except BaseException:
            self.__exit__()
            raise

    def choose(self, state, total_reward, last_reward, steps_left):
        try:
            self._conn.send((state, total_reward, last_reward, steps_left))
        except (OSError, ValueError):
            raise ControllerError("the controller process stopped") from None
        return self._receive()

    def _receive(self):
        timeout = None if self._deadline is None else max(0.0, self._deadline - time.monotonic())
        if not self._conn.poll(timeout):
            raise ControllerTimeout
        # poll() is true once a reply has started; a watchdog stops a child that never finishes it.
        left = 0.0 if self._deadline is None else max(0.0, self._deadline - time.monotonic())
        watchdog = threading.Timer(GRACE + left, self._kill)
        watchdog.start()
        try:
            data = self._conn.recv_bytes(MAX_REPLY)
        except (EOFError, OSError):
            if self._deadline is not None and time.monotonic() > self._deadline:
                raise ControllerTimeout from None
            raise ControllerError("the controller process stopped, or its reply was too long") from None
        finally:
            watchdog.cancel()
        kind, text = data[:1], data[1:].decode("utf-8", "replace")
        if kind == b"A":
            return text
        if kind == b"N":
            raise IllegalAction(f"the action is not a str: {text}")
        raise ControllerError(text if kind == b"E" else "the controller process sent a bad reply")

    def _kill(self):
        """Kill the controller process and every process it started."""
        if os.name == "nt":
            if self._process.is_alive():
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self._process.pid)], capture_output=True)
        else:
            try:
                os.killpg(self._process.pid, signal.SIGKILL)   # the child leads its own process group
            except OSError:
                pass
        self._process.kill()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            self._conn.send(None)
        except (OSError, ValueError):
            pass
        self._process.join(1)
        self._kill()
        self._process.join()
        self._conn.close()
        return False


def _reply(conn, kind, text=""):
    conn.send_bytes(kind + text.encode("utf-8", "replace")[:MAX_REPLY - 1])


def _controller_main(conn, path, problem):
    """The controller process: it never has the engine, the random generator, the seed or the hidden
    numbers. `problem` is the public part only."""
    if hasattr(os, "setsid"):
        os.setsid()                             # its own process group, so cleanup reaches its children
    _reply(conn, b"A")
    try:
        game = Game.from_problem(problem)
        controller = _load_controller_class(path)(game)
        _reply(conn, b"A")
        while (message := conn.recv()) is not None:
            state, *progress = message
            game._set_progress(*progress)
            action = controller.choose_next_action(state)
            if isinstance(action, str):
                _reply(conn, b"A", str.__str__(action))
            else:
                _reply(conn, b"N", repr(action)[:200])
    except EOFError:
        pass
    except BaseException:
        try:
            _reply(conn, b"E", traceback.format_exc())
        except (OSError, ValueError):
            pass
