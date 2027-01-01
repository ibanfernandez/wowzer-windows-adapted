"""A per-session 'personality' so every action of one session fits together."""
from dataclasses import dataclass

from human.distributions import lognormal

PROFILES = {
    # Faster and tidier, but still human.
    "subtle": {"speed": 1.0, "reaction": 0.95, "tremor": 0.7, "curvature": 0.03,
               "overshoot": 0.16, "fitts_a": 0.09, "fitts_b": 0.085},
    "balanced": {"speed": 1.12, "reaction": 1.1, "tremor": 1.0, "curvature": 0.05,
                 "overshoot": 0.25, "fitts_a": 0.10, "fitts_b": 0.10},
    # Slower, shakier and less precise.
    "cautious": {"speed": 1.3, "reaction": 1.25, "tremor": 1.25, "curvature": 0.07,
                 "overshoot": 0.33, "fitts_a": 0.115, "fitts_b": 0.115},
}


@dataclass(frozen=True)
class Persona:
    speed: float
    reaction_scale: float
    tremor: float
    curvature: float
    overshoot: float
    fitts_a: float
    fitts_b: float


def make_persona(rng, profile="balanced"):
    base = PROFILES.get(profile, PROFILES["balanced"])
    return Persona(
        speed=base["speed"] * lognormal(rng, 1.0, 0.07, 0.85, 1.2),
        reaction_scale=base["reaction"] * lognormal(rng, 1.0, 0.10, 0.8, 1.3),
        tremor=base["tremor"] * lognormal(rng, 1.0, 0.25, 0.5, 2.0),
        curvature=base["curvature"] * lognormal(rng, 1.0, 0.35, 0.5, 2.0),
        overshoot=min(0.6, base["overshoot"] * lognormal(rng, 1.0, 0.2, 0.5, 1.8)),
        fitts_a=base["fitts_a"] * lognormal(rng, 1.0, 0.1, 0.8, 1.3),
        fitts_b=base["fitts_b"] * lognormal(rng, 1.0, 0.1, 0.8, 1.3),
    )
