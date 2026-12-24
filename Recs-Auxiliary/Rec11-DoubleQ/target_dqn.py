"""DQN with a target network (Mnih et al., 2015).

The target comes from an older copy of the network.
"""
from common import train


def compute_target(q, q_target, reward, next_state, done, gamma):
    next_value = q_target(next_state).max(dim=1).values   # max_a Q_theta-(s', a)
    return reward + gamma * (1 - done) * next_value


if __name__ == "__main__":
    train("target_dqn", compute_target)
