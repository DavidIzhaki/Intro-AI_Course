# RL Lab

An offline page for watching four RL algorithms learn on a small grid world.
Open `rl_lab.html` in any browser. No installation or internet is needed.

## 1. Choose what to run

- **Algorithm** (top right):
  - *Passive* (learn the value of a fixed policy π): Adaptive Dynamic Programming, Temporal-Difference Learning.
  - *Active* (learn how to act): SARSA, Q-Learning.
- **World preset**: picks the grid. The note under the menu says what each world is meant to show
  (goal, cliff, slippery moves, two goals, risky bridge, ...).

## 2. Set the parameters

| Field | Meaning |
|---|---|
| K, M | K epochs, each of at most M steps (an epoch ends early at a terminal cell) |
| Success p | probability that a move succeeds |
| Fail reward | reward of a failed move. The text under the grid says what a failed move does in this world |
| γ | discount factor |
| Start state | how s ∼ ρ is sampled: random cell, top-left, or the start cell S |
| Seed | same seed, same run |
| α, α rule | step size: constant, or 1/N |

**Behavior policy π_b** (SARSA and Q-Learning only):
- *ε-greedy*, with ε decay = *none*: ε stays fixed. Set ε = 0 for a fully greedy agent.
- *ε-greedy*, with ε decay = *GLIE*: ε(s) = c / N(s)^p, so exploration fades in every state.
- *Boltzmann*: actions are chosen with probability ∝ exp(Q(s,a)/τ).

Press **Apply** after changing settings. This restarts the run.

## 3. Run

| Button | What it does |
|---|---|
| Step | one line of the pseudocode (watch the highlighted line and the Log) |
| Run epoch | one full epoch, animated |
| Run 100 epochs | 100 epochs at once, no animation |
| Run | keeps running; press again to pause. The Speed slider sets the pace |
| Reset | starts over with the same settings |

## 4. Click a cell to

- **inspect**: counts N(s,a), the learned model or Q-values next to the true ones, and the current ε(s).
- **set its policy π(a|s)** (passive algorithms): give a probability to each available action; the last one gets 1 minus the rest.
- **change its reward**.

For SARSA and Q-Learning, tick **show optimal policy** to see the optimal arrows and compare them with what was learned.

## 5. Read the results

- **Grid**: the robot, its counts, and for SARSA/Q-Learning the greedy action of each cell (arrows).
- **3D bars**: the learned values (V(s), or max_a Q(s,a)). With *show V\**, a dashed outline shows the true optimal value.
- **How far are we?**: average error |learned value − true value| after each epoch.
- **How well does it act?** (active only): the return G of each epoch, and the cumulative regret Σ (V*(s₀) − G).
- **Log**: every step, including whether the action was exploration or greedy, and the full update computation.

## Things to try

1. *Mini cliff*, fixed ε = 0.1: run SARSA, then Q-Learning, and compare the greedy arrows and the regret chart.
2. Same world with GLIE: do both reach the path along the cliff? How many epochs does each need?
3. *Two goals*: change γ from 0.5 to 0.95 and watch the optimal policy change.
4. TD with α = 1/N(s) vs a constant α: which error curve drops faster?
