"""Compares answers with the truth."""
from dataclasses import dataclass


@dataclass
class Score:
    """Counts of spots, by truth and answer."""
    taken_right: int = 0
    free_right: int = 0
    taken_as_free: int = 0   # the sign promises a spot that is not there
    free_as_taken: int = 0

    def add(self, truth, answer):
        name = {(True, True): "taken_right", (False, False): "free_right",
                (True, False): "taken_as_free", (False, True): "free_as_taken"}[truth, answer]
        setattr(self, name, getattr(self, name) + 1)

    def report(self):
        taken = self.taken_right + self.taken_as_free
        free = self.free_right + self.free_as_taken
        if not taken + free:
            return "Nothing was compared."

        def share(part, whole):
            return f"{100 * part / whole:.1f} % ({part} of {whole})" if whole else "-"

        return "\n".join([
            f"Right answers:        {share(self.taken_right + self.free_right, taken + free)}",
            f"Taken shown as free:  {share(self.taken_as_free, taken)}",
            f"Free shown as taken:  {share(self.free_as_taken, free)}",
        ])
