"""Double DQN (van Hasselt, Guez and Silver, 2016).

The trained network chooses the action, and its older copy gives the value.
"""
from common import train


def compute_target(q, q_target, reward, next_state, done, gamma):
    best_action = q(next_state).argmax(dim=1, keepdim=True)                   # argmax_a Q_theta(s', a)
    next_value = q_target(next_state).gather(1, best_action).squeeze(1)       # Q_theta-(s', best_action)
    return reward + gamma * (1 - done) * next_value


if __name__ == "__main__":
    train("double_dqn", compute_target)
