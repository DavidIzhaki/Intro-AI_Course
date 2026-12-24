"""DQN without a target network.

The network that we train also gives the target.
"""
from common import train


def compute_target(q, q_target, reward, next_state, done, gamma):
    next_value = q(next_state).max(dim=1).values          # max_a Q_theta(s', a)
    return reward + gamma * (1 - done) * next_value


if __name__ == "__main__":
    train("dqn", compute_target)
