"""Everything that is the same for the three agents.

    Network       the network of the 2015 DQN paper
    RMSProp       the optimizer of the 2015 DQN code
    Games         many copies of one Atari game, played side by side
    ReplayBuffer  the last million steps
    evaluate      what does the network expect, and what does it really get?
    train         the training loop

One step = one action of the agent = 4 frames of the game.
"""
import argparse
import csv
import os
import time
from pathlib import Path

import numpy as np
import torch
from ale_py.vector_env import AtariVectorEnv
from torch import nn


# ---------------------------------------------------------------- settings

def read_settings():
    p = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--game", default="space_invaders", help="for example space_invaders, asterix, pong")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--steps", type=int, default=10_000_000, help="how long to train")
    p.add_argument("--folder", default="runs", help="where to save the results")
    # The values of the 2015 DQN paper
    p.add_argument("--gamma", type=float, default=0.99)
    p.add_argument("--learning-rate", type=float, default=0.00025)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--replay-size", type=int, default=1_000_000, help="7 GB of memory for a million steps")
    p.add_argument("--learn-start", type=int, default=50_000, help="play this many steps before learning")
    p.add_argument("--update-every", type=int, default=4, help="steps between two updates of the network")
    p.add_argument("--copy-every", type=int, default=10_000, help="steps between two copies to the target network")
    p.add_argument("--epsilon-steps", type=int, default=1_000_000, help="epsilon goes from 1 to 0.1 in this many steps")
    # Technical
    p.add_argument("--num-games", type=int, default=16, help="copies of the game played side by side")
    p.add_argument("--game-threads", type=int, default=2)
    p.add_argument("--eval-every", type=int, default=250_000, help="evaluate and save every this many steps")
    p.add_argument("--print-every", type=int, default=10_000)
    s = p.parse_args()

    # All copies move together, so the step counter jumps by num_games each time.
    for name in ["learn_start", "copy_every", "eval_every", "print_every", "steps"]:
        if getattr(s, name) % s.num_games != 0:
            p.error(f"{name} must be a multiple of num_games ({s.num_games})")
    if s.num_games % s.update_every != 0:
        p.error("num_games must be a multiple of update_every")
    return s


# ---------------------------------------------------------------- network

class Network(nn.Module):
    """Input: the last 4 screens, 84x84 each. Output: Q(s, a) for every action a."""

    def __init__(self, num_actions):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Conv2d(4, 32, kernel_size=8, stride=4), nn.ReLU(),
            nn.Conv2d(32, 64, kernel_size=4, stride=2), nn.ReLU(),
            nn.Conv2d(64, 64, kernel_size=3, stride=1), nn.ReLU(),
            nn.Flatten(),
            nn.Linear(64 * 7 * 7, 512), nn.ReLU(),
            nn.Linear(512, num_actions),
        )

    def forward(self, screens):
        return self.layers(screens.float() / 255)


class RMSProp:
    """The optimizer of the 2015 DQN code. PyTorch's RMSprop puts the 0.01 in a different place.

        g  = 0.95 g  + 0.05 grad
        g2 = 0.95 g2 + 0.05 grad^2
        theta = theta - learning_rate * grad / sqrt(g2 - g^2 + 0.01)

    The torch._foreach_ functions do the same thing to all the layers at once.
    """

    def __init__(self, parameters, learning_rate):
        self.theta = list(parameters)
        self.learning_rate = learning_rate
        self.g = [torch.zeros_like(p) for p in self.theta]
        self.g2 = [torch.zeros_like(p) for p in self.theta]

    @torch.no_grad()
    def step(self, loss):
        grad = torch.autograd.grad(loss, self.theta)
        torch._foreach_mul_(self.g, 0.95)
        torch._foreach_add_(self.g, grad, alpha=0.05)
        torch._foreach_mul_(self.g2, 0.95)
        torch._foreach_addcmul_(self.g2, grad, grad, value=0.05)
        root = torch._foreach_addcmul(self.g2, self.g, self.g, value=-1)
        torch._foreach_clamp_min_(root, 0)                # rounding can make it a little negative
        torch._foreach_add_(root, 0.01)
        torch._foreach_sqrt_(root)
        torch._foreach_addcdiv_(self.theta, grad, root, value=-self.learning_rate)


# ---------------------------------------------------------------- games

class Games:
    """Copies of one Atari game that are played side by side."""

    def __init__(self, game, num_games, threads):
        self.envs = AtariVectorEnv(
            game=game, num_envs=num_games, num_threads=threads,
            frameskip=4, stack_num=4, noop_max=30, repeat_action_probability=0.0,
            reward_clipping=False, use_fire_reset=False, autoreset_mode="SameStep")
        self.num_actions = int(self.envs.single_action_space.n)

    def reset(self, seed):
        screens, info = self.envs.reset(seed=seed)
        self.lives = info["lives"].copy()
        return screens

    def step(self, actions):
        """Returns: the new screens, the points, done (a life was lost), over (the game ended).

        When a game is over, a new one starts right away, and its first screen is returned.
        """
        screens, points, terminated, truncated, info = self.envs.step(actions)
        over = terminated | truncated
        done = over | (info["lives"] < self.lives)        # as in 2015: a lost life ends the episode
        self.lives = info["lives"].copy()
        return screens, points, done, over


def choose_actions(q, screens, epsilon, rng, device):
    """epsilon-greedy. Also returns max_a Q(s, a)."""
    with torch.no_grad():
        max_q, actions = q(torch.from_numpy(screens).to(device)).max(dim=1)
    actions = actions.cpu().numpy()
    explore = rng.random(len(actions)) < epsilon
    actions[explore] = rng.integers(q.layers[-1].out_features, size=explore.sum())
    return actions, max_q


# ---------------------------------------------------------------- replay buffer

class ReplayBuffer:
    """Keeps every screen once. The 4 screens of a state are put together when we sample."""

    def __init__(self, size, num_games):
        self.length = size // num_games                   # steps that we keep from each copy of the game
        shape = (self.length, num_games)
        self.screen = np.full(shape + (84, 84), 0, np.uint8)     # np.full takes all the memory now, not little by little
        self.action = np.zeros(shape, np.int64)
        self.reward = np.zeros(shape, np.float32)
        self.done = np.zeros(shape, np.float32)
        self.first = np.zeros(shape, bool)                # is it the first screen of a new game?
        self.added = 0

    def add(self, screen, action, reward, done, first):
        t = self.added % self.length
        self.screen[t], self.action[t], self.reward[t] = screen, action, reward
        self.done[t], self.first[t] = done, first
        self.added += 1

    def sample(self, batch_size, rng):
        """Returns 5 screens in a row: the first 4 are the state, the last 4 are the next state."""
        stored = min(self.added, self.length)
        oldest = self.added - stored
        # Each sample needs 3 steps before it and 1 step after it
        t = oldest + rng.integers(3, stored - 1, size=batch_size)
        game = rng.integers(self.screen.shape[1], size=batch_size)

        times = (t[:, None] + np.arange(-3, 2)) % self.length
        screens = self.screen[times, game[:, None]]

        # If a new game started on the way, the screens before it are from the old game: make them black
        first = self.first[times, game[:, None]]
        for i in range(3):
            from_old_game = first[:, i + 1:4].any(axis=1)
            screens[from_old_game, i] = 0

        t = t % self.length
        return screens, self.action[t, game], self.reward[t, game], self.done[t, game]


# ---------------------------------------------------------------- evaluation

def evaluate(q, settings, device, num_games=16, epsilon=0.05):
    """Play the first game of each copy to its end, and compare in every state:

        expected   max_a Q(s, a)
        actual     the discounted return that the agent really got from s

    The actual return uses the same rewards, the same gamma and the same end (a lost life) as the training.
    """
    games = Games(settings.game, num_games, settings.game_threads)
    screens = games.reset(seed=10_000)                    # always the same games, for every agent
    rng = np.random.default_rng(10_000)
    playing = np.ones(num_games, bool)
    history = []
    while playing.any():
        actions, max_q = choose_actions(q, screens, epsilon, rng, device)
        screens, points, done, over = games.step(actions)
        history.append((max_q.cpu().numpy(), points, done, playing.copy()))
        playing &= ~over
    expected, points, done, played = (np.array(x) for x in zip(*history))

    actual = np.zeros(expected.shape)
    after = np.zeros(num_games)
    for t in reversed(range(len(points))):                # from the end of the game to its start
        after = np.sign(points[t]) + settings.gamma * (1 - done[t]) * after
        actual[t] = after

    return {
        "expected": expected[played].mean(),
        "actual": actual[played].mean(),
        "share_too_high": (expected > actual)[played].mean(),
        "score": (points * played).sum(axis=0).mean(),
    }


# ---------------------------------------------------------------- training

def train(agent_name, compute_target):
    s = read_settings()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cuda":
        torch.set_num_threads(1)                          # leave the processor to the other runs
        torch.backends.cudnn.benchmark = True
    folder = Path(s.folder) / f"{s.game}_{agent_name}_seed{s.seed}"
    folder.mkdir(parents=True, exist_ok=True)
    checkpoint_file, log_file = folder / "checkpoint.pt", folder / "log.csv"

    # 1. Create everything
    torch.manual_seed(s.seed)
    games = Games(s.game, s.num_games, s.game_threads)
    q = Network(games.num_actions).to(device)
    q_target = Network(games.num_actions).to(device)
    q_target.load_state_dict(q.state_dict())
    optimizer = RMSProp(q.parameters(), s.learning_rate)
    replay = ReplayBuffer(s.replay_size, s.num_games)
    step = 0

    # 2. Continue from the last checkpoint, if there is one
    if checkpoint_file.exists():
        saved = torch.load(checkpoint_file, map_location=device)
        if saved["settings"] != learning_settings(s):
            raise SystemExit(f"{folder} has a run with other settings. Use another --folder.\n"
                             f"there: {saved['settings']}\n here: {learning_settings(s)}")
        step = saved["step"]
        q.load_state_dict(saved["q"])
        q_target.load_state_dict(saved["q_target"])
        optimizer.g, optimizer.g2 = saved["g"], saved["g2"]
        print(f"continue from step {step:,}", flush=True)
    if step >= s.steps:
        print("already done", flush=True)
        return
    rng = np.random.default_rng([s.seed, step])
    screens = games.reset(seed=1000 * s.seed + step)
    first = np.ones(s.num_games, bool)

    def play_one_step():
        nonlocal screens, first
        epsilon = max(0.1, 1 - 0.9 * max(0, step - s.learn_start) / s.epsilon_steps)
        actions, _ = choose_actions(q, screens, epsilon, rng, device)
        new_screens, points, done, over = games.step(actions)
        replay.add(screens[:, -1], actions, np.sign(points), done, first)     # rewards are clipped to -1, 0, 1
        screens, first = new_screens, over

    def learn():
        batch = replay.sample(s.batch_size, rng)
        five_screens, action, reward, done = (torch.from_numpy(x).to(device) for x in batch)
        state, next_state = five_screens[:, :4], five_screens[:, 1:]
        with torch.no_grad():
            target = compute_target(q, q_target, reward, next_state, done, s.gamma)
        prediction = q(state).gather(1, action[:, None]).squeeze(1)
        # Huber loss: its gradient is the error, clipped to [-1, 1]
        loss = nn.functional.huber_loss(prediction, target, reduction="sum")
        optimizer.step(loss)

    # The replay buffer is not saved (it is 7 GB). After a stop, fill it again with the current agent.
    if step > 0:
        print("filling the replay buffer again", flush=True)
    for _ in range(min(step, s.replay_size) // s.num_games):
        play_one_step()

    # 3. The training loop
    last_time, last_step = time.time(), step
    while step < s.steps:
        play_one_step()
        step += s.num_games

        if step >= s.learn_start:
            for _ in range(s.num_games // s.update_every):
                learn()

        if step % s.copy_every == 0:
            q_target.load_state_dict(q.state_dict())

        if step % s.print_every == 0:
            speed = (step - last_step) / (time.time() - last_time)
            print(f"step {step:,}  speed {speed:.0f} steps/s", flush=True)
            last_time, last_step = time.time(), step

        if step % s.eval_every == 0 or step >= s.steps:
            result = evaluate(q, s, device)
            print(f"step {step:,}  " + "  ".join(f"{k} {v:.2f}" for k, v in result.items()), flush=True)
            if not np.isfinite(result["expected"]):
                raise SystemExit("the values of the network are not numbers any more")
            write_log(log_file, {"step": step, **result})
            save(checkpoint_file, {"step": step, "q": q.state_dict(), "q_target": q_target.state_dict(),
                                   "g": optimizer.g, "g2": optimizer.g2, "settings": learning_settings(s)})
            if step % 1_000_000 == 0 or step >= s.steps:
                save(folder / f"network_{step}.pt", q.state_dict())
            last_time, last_step = time.time(), step
    print("done", flush=True)


def learning_settings(s):
    """The settings that must stay the same when we continue a run."""
    free = ["steps", "folder", "print_every", "game_threads"]
    return {name: value for name, value in vars(s).items() if name not in free}


def save(file, data):
    """Write to a temporary file first, so a stop in the middle never leaves a broken file."""
    temporary = file.with_suffix(".tmp")
    torch.save(data, temporary)
    os.replace(temporary, file)


def write_log(file, row):
    """Add one row. If we continued from a checkpoint, a row of the same step is replaced."""
    rows = []
    if file.exists():
        with open(file, newline="") as f:
            rows = [r for r in csv.DictReader(f) if int(r["step"]) < row["step"]]
    temporary = file.with_suffix(".tmp")
    with open(temporary, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        writer.writeheader()
        writer.writerows(rows + [row])
    os.replace(temporary, file)
