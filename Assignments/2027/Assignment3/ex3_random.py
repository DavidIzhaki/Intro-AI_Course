"""Random controller: picks uniformly among the legal actions. It learns nothing."""
import random


def legal_actions(game, state):
    """Every legal action in the state, worked out from the rules in the PDF of Assignment 2."""
    trucks_t, ferries_t, packages_t, _ = state
    trucks = {t: (loc, load, alive) for t, loc, load, alive in trucks_t}
    actions = ["RESET"]
    for f, port, _ in ferries_t:
        actions += [f"SAIL{{{f},{port},{q}}}" for q in sorted(game.ferry_ports[f]) if q != port]
    for t, (loc, load, alive) in trucks.items():
        if not alive:
            continue
        kind, where = loc
        if kind == "on":
            actions.append(f"DISEMBARK{{{t},{where}}}")
            continue
        room = game.truck_capacity[t] - load
        actions += [f"DRIVE{{{t},{where},{near}}}" for near in sorted(game.neighbors[where])]
        actions += [f"BOARD{{{t},{f}}}" for f, port, aboard in ferries_t
                    if port == where and aboard < game.ferry_capacity[f]]
        for p, (kind_p, place) in packages_t:
            fits = game.package_weight[p] <= room
            if (kind_p, place) == ("in", t):
                actions.append(f"UNLOAD{{{p},{t}}}")
            elif (kind_p, place) == ("at", where) and fits:
                actions.append(f"LOAD{{{p},{t}}}")
            elif kind_p == "in" and fits and trucks[place][0] == ("at", where) and not trucks[place][2]:
                actions.append(f"RESCUE{{{p},{place},{t}}}")
    return actions


class Controller:
    def __init__(self, game):
        self.game = game

    def choose_next_action(self, state):
        return random.choice(legal_actions(self.game, state))
