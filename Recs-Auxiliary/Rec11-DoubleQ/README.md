# DQN, Target DQN and Double DQN on Atari

Train the three agents of the practice yourself, and compare what each network **expects** with what the agent **really gets**.

## 1. The files

| File | What is in it |
|---|---|
| `dqn.py` | DQN without a target network |
| `target_dqn.py` | DQN with a target network |
| `double_dqn.py` | Double DQN |
| `common.py` | everything that is the same for the three: the network, the replay buffer, the training loop, the evaluation |
| `run_all.py` | trains many agents, several at the same time |

Start with the three agent files. Each one is about 15 lines, and only the target is different.

## 2. Install

You need Python 3.10 or newer, on Linux or on WSL2 in Windows. The Atari games come with `ale-py`.

```bash
sudo apt install python3-venv        # only once, on a new Ubuntu
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 3. Train one agent

```bash
python double_dqn.py --game space_invaders
```

This trains for 10 million steps (40 million frames). The paper trained for 50 million steps.
It needs a GPU and about 8 GB of memory.
For a first try on a small computer:

```bash
python double_dqn.py --game pong --steps 200000 --replay-size 50000 --learn-start 10000 --epsilon-steps 100000 --eval-every 50000 --folder small
```

This is enough to see that everything works, not enough to play well.

To stop, press Ctrl+C. Run the same command again, and it continues from the last checkpoint.
A checkpoint is saved every 250,000 steps. Before it continues, it plays up to a million steps to fill the replay buffer again.
With a larger `--steps`, a finished run is trained further.
`python double_dqn.py --help` shows all the settings.

## 4. Train all of them

```bash
python run_all.py --benchmark 1 2 4     # how many runs at the same time is the fastest here?
python run_all.py --parallel 4          # 2 games x 3 agents x 3 seeds = 18 runs
```

- Every run needs about 8 GB of memory. WSL2 takes only half of the memory of Windows, unless you change it in `.wslconfig`.
- For a long run, start it inside `tmux`, so it goes on when the window is closed, and turn off the sleep mode of the computer.

## 5. Read the results

Every run has its own folder, for example `runs/asterix_double_dqn_seed1`:

| File | What is in it |
|---|---|
| `log.csv` | one row for every 250,000 steps |
| `network_*.pt` | the network, saved every million steps |
| `checkpoint.pt` | what is needed to continue after a stop |
| `output.txt` | what the run printed (only with `run_all.py`) |

The columns of `log.csv`, over 16 games that start in the same way for every agent:

| Column | Meaning |
|---|---|
| `expected` | the average of max_a Q(s, a) over the states of the games |
| `actual` | the average discounted return that the agent really got from the same states |
| `share_too_high` | in what part of the states the network expected more than it got |
| `score` | the average score of a game |

## 6. Good to know

- The network and the settings, except for the length of the training, are those of the 2015 DQN paper: Mnih et al., *Human-level control through deep reinforcement learning*.
- While learning, every reward is clipped to -1, 0 or 1, and losing a life ends the episode. `actual` is computed in the same way, so it can be compared with `expected`. `score` is the real score of the game.
- When we evaluate, 5% of the actions are random, as in the paper. The network does not know this, so a small gap is normal.
- Without a target network, `expected` can become very large. Use a logarithmic axis when you draw it.
- 16 copies of the game are played side by side. There is still one update for every 4 steps, as in the paper.
- The replay buffer is not saved. After a stop it is filled again by the current agent, so a run that was stopped is not exactly the same as one that was not.
