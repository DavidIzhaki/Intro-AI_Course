class Controller:
    """Hidden Island Logistics controller. See the assignment PDF for the rules."""

    def __init__(self, game):
        """game: the read-only information you are given about the problem, and the getters of the run.
        The probabilities and the package rewards are not in it: you must learn them.
        Precompute what you need here."""
        self.game = game

    def choose_next_action(self, state):
        """Return one legal action string, for example "DRIVE{10,1,2}" or "RESET".

        state = (trucks_t, ferries_t, packages_t, total_packages_remaining)
        It is the outcome of your previous action: compare it with the previous state to learn.
        """
        raise NotImplementedError
