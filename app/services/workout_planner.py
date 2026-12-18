"""Smart workout planner.

Constraint-based exercise selection + a 4-week periodised prescription +
double-progression load adjustment.

Pure Python, no I/O and fully deterministic: the same request always returns
the same plan, which makes it easy to test and to explain to users.

How it works
------------
1. Equipment (from a gym's listing or the user's own kit), injuries and
   experience level filter an exercise library down to what is usable.
2. A split is chosen from days/week and experience (full body, upper/lower,
   push/pull/legs).  Every session is a list of prioritised movement-pattern
   slots (squat, hinge, push, pull...).
3. Each slot is filled by scoring the usable exercises (goal fit, equipment
   preference, fatigue cost, variety across the week).
4. Sessions are trimmed, lowest priority first, until they fit the time budget.
5. A 4-week mesocycle (foundation, build, peak, deload) sets sets/RPE per
   week.  Optional 1RMs become working weights through an Epley-based model.
6. Optional readiness inputs (sleep, soreness, stress) autoregulate volume.

`next_load` is the companion progression engine: feed it what the user
actually lifted and it returns the next prescription.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Set

GOALS = ("strength", "hypertrophy", "fat_loss", "endurance", "general")
EXPERIENCE = ("beginner", "intermediate", "advanced")
INJURY_AREAS = ("knee", "shoulder", "lower_back", "wrist", "elbow")
ALL_EQUIPMENT = (
    "barbell", "rack", "dumbbell", "kettlebell", "bench", "cable", "machine",
    "pullup_bar", "bands", "treadmill", "bike", "rower", "elliptical",
)
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DISCLAIMER = (
    "General fitness guidance, not medical advice. Stop any exercise that causes "
    "sharp or lasting pain and check with a doctor or physio if you have an injury."
)

# --------------------------------------------------------------------------
# Equipment text -> canonical equipment
# --------------------------------------------------------------------------
_KEYWORDS: Dict[str, Sequence[str]] = {
    "barbell": ("barbell", "olympic", "ez bar", "ez-bar", "weight plate", "plates"),
    "rack": ("rack", "power cage", "squat stand"),
    "dumbbell": ("dumbbell", "dumbell", "dumb bell"),
    "kettlebell": ("kettlebell", "kettle bell"),
    "bench": ("bench",),
    "cable": ("cable", "pulley", "pulldown", "lat pull", "crossover"),
    "machine": (
        "leg press", "hack squat", "pec deck", "leg curl", "leg extension", "smith",
        "selectorized", "plate loaded", "plate-loaded", "chest press", "shoulder press",
        "strength machine", "weight machine", "resistance machine",
    ),
    "pullup_bar": ("pull-up", "pullup", "pull up", "chin-up", "chin up", "power tower"),
    "bands": ("band",),
    "treadmill": ("treadmill",),
    "bike": ("bike", "cycling", "spinning", "spin bike"),
    "rower": ("rower", "rowing", "ergometer"),
    "elliptical": ("elliptical", "cross trainer", "crosstrainer"),
}
_BUNDLES: Dict[str, Sequence[str]] = {
    "free weight": ("dumbbell", "barbell", "bench", "rack"),
    "full gym": ALL_EQUIPMENT,
    "cardio": ("treadmill", "bike", "rower", "elliptical"),
}


def canon_equipment(texts: Optional[Iterable[str]]) -> Set[str]:
    """Map free-text equipment names ("Squat Rack", "dumbbells") to canonical tags."""
    found: Set[str] = set()
    for raw in texts or []:
        s = str(raw).strip().lower().replace("_", " ")
        if not s:
            continue
        if s in ALL_EQUIPMENT:
            found.add(s.replace(" ", "_"))
        if s == "pullup bar":
            found.add("pullup_bar")
        for canon, words in _KEYWORDS.items():
            if any(w in s for w in words):
                found.add(canon)
        for key, members in _BUNDLES.items():
            if key in s:
                found.update(members)
    return found


# --------------------------------------------------------------------------
# Exercise library
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Ex:
    id: str
    name: str
    pattern: str
    muscles: tuple
    equip: tuple          # ALL of these are required; empty = bodyweight
    level: int            # 1 beginner-friendly .. 3 advanced
    kind: str             # compound | isolation | cardio
    fatigue: int          # 1 low .. 3 high systemic cost
    stress: tuple = ()    # injury areas this exercise loads
    unit: str = "reps"    # reps | seconds | meters


def _x(id, name, pattern, muscles, equip, level, kind, fatigue, stress="", unit="reps") -> Ex:
    return Ex(id, name, pattern, tuple(muscles.split()), tuple(equip.split()),
              level, kind, fatigue, tuple(stress.split()), unit)


LIB: List[Ex] = [
    # squat
    _x("back_squat", "Barbell Back Squat", "squat", "quads glutes", "barbell rack", 2, "compound", 3, "knee lower_back"),
    _x("goblet_squat", "Goblet Squat", "squat", "quads glutes", "dumbbell", 1, "compound", 2, "knee"),
    _x("leg_press", "Leg Press", "squat", "quads glutes", "machine", 1, "compound", 2, "knee"),
    _x("bw_squat", "Bodyweight Squat", "squat", "quads glutes", "", 1, "compound", 1, "knee"),
    _x("box_squat", "Sit-to-Stand (Box Squat)", "squat", "quads glutes", "bench", 1, "compound", 1, "knee"),
    # lunge
    _x("walking_lunge", "Dumbbell Walking Lunge", "lunge", "quads glutes", "dumbbell", 2, "compound", 2, "knee"),
    _x("split_squat", "Bulgarian Split Squat", "lunge", "quads glutes", "dumbbell bench", 3, "compound", 3, "knee"),
    _x("reverse_lunge", "Reverse Lunge", "lunge", "quads glutes", "", 1, "compound", 2, "knee"),
    _x("step_up", "Dumbbell Step-Up", "lunge", "quads glutes", "dumbbell bench", 2, "compound", 2, "knee"),
    # hinge
    _x("deadlift", "Conventional Deadlift", "hinge", "hamstrings glutes back", "barbell", 3, "compound", 3, "lower_back"),
    _x("rdl", "Romanian Deadlift", "hinge", "hamstrings glutes", "barbell", 2, "compound", 3, "lower_back"),
    _x("db_rdl", "Dumbbell Romanian Deadlift", "hinge", "hamstrings glutes", "dumbbell", 1, "compound", 2, "lower_back"),
    _x("kb_swing", "Kettlebell Swing", "hinge", "glutes hamstrings", "kettlebell", 2, "compound", 2, "lower_back"),
    _x("pull_through", "Cable Pull-Through", "hinge", "glutes hamstrings", "cable", 1, "compound", 2),
    # glute
    _x("hip_thrust", "Barbell Hip Thrust", "glute", "glutes", "barbell bench", 2, "compound", 2),
    _x("db_hip_thrust", "Dumbbell Hip Thrust", "glute", "glutes", "dumbbell bench", 1, "compound", 2),
    _x("glute_bridge", "Glute Bridge", "glute", "glutes", "", 1, "isolation", 1),
    _x("sl_glute_bridge", "Single-Leg Glute Bridge", "glute", "glutes", "", 2, "isolation", 1),
    _x("cable_kickback", "Cable Glute Kickback", "glute", "glutes", "cable", 1, "isolation", 1),
    # hamstring / quad / calves
    _x("leg_curl", "Hamstring Curl Machine", "hamstring", "hamstrings", "machine", 1, "isolation", 1),
    _x("slider_curl", "Towel Hamstring Curl", "hamstring", "hamstrings", "", 2, "isolation", 1),
    _x("leg_ext", "Leg Extension", "quad_iso", "quads", "machine", 1, "isolation", 1, "knee"),
    _x("calf_raise_machine", "Standing Calf Raise", "calves", "calves", "machine", 1, "isolation", 1),
    _x("calf_raise_bw", "Single-Leg Calf Raise", "calves", "calves", "", 1, "isolation", 1),
    # horizontal push
    _x("bench", "Barbell Bench Press", "push_h", "chest triceps shoulders", "barbell bench", 2, "compound", 3, "shoulder wrist"),
    _x("db_bench", "Dumbbell Bench Press", "push_h", "chest triceps shoulders", "dumbbell bench", 1, "compound", 2, "shoulder"),
    _x("db_floor_press", "Dumbbell Floor Press", "push_h", "chest triceps", "dumbbell", 1, "compound", 2),
    _x("machine_chest", "Machine Chest Press", "push_h", "chest triceps", "machine", 1, "compound", 2),
    _x("incline_db", "Incline Dumbbell Press", "push_h", "chest shoulders triceps", "dumbbell bench", 2, "compound", 2, "shoulder"),
    _x("pushup", "Push-Up", "push_h", "chest triceps shoulders", "", 1, "compound", 1, "wrist"),
    _x("band_chest_press", "Band Chest Press", "push_h", "chest triceps", "bands", 1, "compound", 1),
    _x("dips", "Parallel-Bar Dips", "push_h", "chest triceps", "pullup_bar", 3, "compound", 3, "shoulder elbow"),
    _x("cable_fly", "Cable Chest Fly", "push_h", "chest", "cable", 2, "isolation", 1, "shoulder"),
    # vertical push
    _x("ohp", "Barbell Overhead Press", "push_v", "shoulders triceps", "barbell", 2, "compound", 3, "shoulder lower_back"),
    _x("db_press", "Dumbbell Shoulder Press", "push_v", "shoulders triceps", "dumbbell", 1, "compound", 2, "shoulder"),
    _x("machine_press", "Machine Shoulder Press", "push_v", "shoulders triceps", "machine", 1, "compound", 2, "shoulder"),
    _x("pike_pushup", "Pike Push-Up", "push_v", "shoulders triceps", "", 2, "compound", 2, "shoulder wrist"),
    _x("band_press", "Band Overhead Press", "push_v", "shoulders triceps", "bands", 1, "compound", 1, "shoulder"),
    # delts
    _x("lat_raise", "Dumbbell Lateral Raise", "lateral_delt", "shoulders", "dumbbell", 1, "isolation", 1),
    _x("cable_lat_raise", "Cable Lateral Raise", "lateral_delt", "shoulders", "cable", 1, "isolation", 1),
    _x("band_lat_raise", "Band Lateral Raise", "lateral_delt", "shoulders", "bands", 1, "isolation", 1),
    _x("face_pull", "Cable Face Pull", "rear_delt", "shoulders back", "cable", 1, "isolation", 1),
    _x("rev_fly", "Bent-Over Reverse Fly", "rear_delt", "shoulders back", "dumbbell", 1, "isolation", 1),
    _x("band_pull_apart", "Band Pull-Apart", "rear_delt", "shoulders back", "bands", 1, "isolation", 1),
    _x("rev_pec_deck", "Reverse Pec Deck", "rear_delt", "shoulders back", "machine", 1, "isolation", 1),
    _x("prone_t", "Prone T-Raise", "rear_delt", "shoulders back", "", 1, "isolation", 1),
    # vertical pull
    _x("pullup", "Pull-Up", "pull_v", "back biceps", "pullup_bar", 3, "compound", 3, "shoulder elbow"),
    _x("chinup", "Chin-Up", "pull_v", "back biceps", "pullup_bar", 3, "compound", 3, "shoulder elbow"),
    _x("lat_pulldown", "Lat Pulldown", "pull_v", "back biceps", "cable", 1, "compound", 2),
    _x("assisted_pullup", "Assisted Pull-Up Machine", "pull_v", "back biceps", "machine", 2, "compound", 2, "elbow"),
    _x("band_pulldown", "Band Lat Pulldown", "pull_v", "back biceps", "bands", 1, "compound", 1),
    # horizontal pull
    _x("bb_row", "Barbell Bent-Over Row", "pull_h", "back biceps", "barbell", 2, "compound", 3, "lower_back"),
    _x("db_row", "One-Arm Dumbbell Row", "pull_h", "back biceps", "dumbbell", 1, "compound", 2),
    _x("seated_row", "Seated Cable Row", "pull_h", "back biceps", "cable", 1, "compound", 2),
    _x("machine_row", "Chest-Supported Machine Row", "pull_h", "back biceps", "machine", 1, "compound", 2),
    _x("cs_db_row", "Chest-Supported Dumbbell Row", "pull_h", "back biceps", "dumbbell bench", 1, "compound", 2),
    _x("band_row", "Band Row", "pull_h", "back biceps", "bands", 1, "compound", 1),
    _x("inv_row", "Inverted Row", "pull_h", "back biceps", "pullup_bar", 2, "compound", 2),
    _x("superman", "Prone Superman Pull", "pull_h", "back", "", 1, "isolation", 1, "lower_back"),
    # arms
    _x("db_curl", "Dumbbell Curl", "biceps", "biceps", "dumbbell", 1, "isolation", 1, "elbow"),
    _x("hammer_curl", "Hammer Curl", "biceps", "biceps", "dumbbell", 1, "isolation", 1, "elbow"),
    _x("cable_curl", "Cable Curl", "biceps", "biceps", "cable", 1, "isolation", 1, "elbow"),
    _x("band_curl", "Band Curl", "biceps", "biceps", "bands", 1, "isolation", 1, "elbow"),
    _x("bb_curl", "Barbell Curl", "biceps", "biceps", "barbell", 1, "isolation", 1, "elbow wrist"),
    _x("pushdown", "Cable Triceps Pushdown", "triceps", "triceps", "cable", 1, "isolation", 1, "elbow"),
    _x("oh_ext", "Overhead Dumbbell Triceps Extension", "triceps", "triceps", "dumbbell", 1, "isolation", 1, "elbow shoulder"),
    _x("band_pushdown", "Band Triceps Pushdown", "triceps", "triceps", "bands", 1, "isolation", 1, "elbow"),
    _x("bench_dip", "Bench Dip", "triceps", "triceps", "bench", 1, "isolation", 2, "shoulder wrist elbow"),
    _x("close_pushup", "Close-Grip Push-Up", "triceps", "triceps chest", "", 1, "compound", 1, "wrist elbow"),
    # core
    _x("plank", "Plank", "core", "core", "", 1, "isolation", 1, "", "seconds"),
    _x("side_plank", "Side Plank", "core", "core", "", 1, "isolation", 1, "", "seconds"),
    _x("dead_bug", "Dead Bug", "core", "core", "", 1, "isolation", 1),
    _x("hanging_knee_raise", "Hanging Knee Raise", "core", "core", "pullup_bar", 2, "isolation", 1, "shoulder"),
    _x("cable_crunch", "Cable Crunch", "core", "core", "cable", 2, "isolation", 1),
    _x("pallof", "Cable Pallof Press", "core", "core", "cable", 1, "isolation", 1),
    _x("band_pallof", "Band Pallof Press", "core", "core", "bands", 1, "isolation", 1),
    _x("suitcase_carry", "Suitcase Carry", "core", "core back", "dumbbell", 1, "compound", 2, "", "meters"),
    # cardio
    _x("c_bike", "Stationary Bike", "cardio", "", "bike", 1, "cardio", 1),
    _x("c_rower", "Rowing Machine", "cardio", "", "rower", 1, "cardio", 1, "lower_back"),
    _x("c_treadmill", "Treadmill (incline walk or jog)", "cardio", "", "treadmill", 1, "cardio", 1),
    _x("c_elliptical", "Elliptical", "cardio", "", "elliptical", 1, "cardio", 1),
    _x("c_jump_rope", "Jump Rope", "cardio", "", "", 1, "cardio", 1, "knee"),
    _x("c_walk", "Brisk Walk or Easy Jog (outdoors)", "cardio", "", "", 1, "cardio", 1),
]

# --------------------------------------------------------------------------
# Programming tables
# --------------------------------------------------------------------------
GOAL_PARAMS = {
    "strength":    dict(main=(3, 6),   acc=(6, 10),  iso=(8, 12),  rest=(150, 90, 60), rpe=8.0, cardio=0),
    "hypertrophy": dict(main=(6, 10),  acc=(8, 12),  iso=(12, 15), rest=(105, 75, 60), rpe=8.0, cardio=0),
    "fat_loss":    dict(main=(8, 12),  acc=(10, 15), iso=(12, 15), rest=(75, 60, 45),  rpe=7.5, cardio=12),
    "endurance":   dict(main=(12, 20), acc=(12, 20), iso=(15, 20), rest=(45, 45, 30),  rpe=7.0, cardio=18),
    "general":     dict(main=(8, 12),  acc=(10, 15), iso=(10, 15), rest=(90, 60, 45),  rpe=7.5, cardio=8),
}

EQUIP_PREF = {
    "strength":    {"barbell": 2.0, "dumbbell": 1.0, "machine": 0.5, "cable": 0.3},
    "hypertrophy": {"barbell": 1.0, "dumbbell": 1.5, "machine": 1.5, "cable": 1.5},
    "fat_loss":    {"dumbbell": 1.5, "kettlebell": 1.5, "machine": 1.0, "barbell": 1.0, "bodyweight": 1.0},
    "endurance":   {"bodyweight": 1.5, "dumbbell": 1.0, "kettlebell": 1.5, "bands": 1.0},
    "general":     {"dumbbell": 1.5, "machine": 1.0, "barbell": 1.0, "cable": 1.0},
}

LEVEL_CAP = {"beginner": 1, "intermediate": 3, "advanced": 3}

WEEKS = (
    dict(week=1, label="Foundation", rpe=-1.0, deload=False,
         note="Leave 2-3 reps in reserve and groove your technique."),
    dict(week=2, label="Build", rpe=0.0, deload=False,
         note="Same exercises, push loads up a little where it feels solid."),
    dict(week=3, label="Peak", rpe=0.5, deload=False,
         note="Hardest week: extra set on main lifts (non-beginners), 1-2 reps in reserve."),
    dict(week=4, label="Deload", rpe=-2.0, deload=True,
         note="Recovery week: fewer sets, easy effort. You come back stronger."),
)

# slot = (movement pattern, priority); priority 1 = must keep, higher = first to drop
TEMPLATES = {
    "full_a": ("Full Body A", [("squat", 1), ("push_h", 1), ("pull_h", 1), ("hinge", 2), ("push_v", 3), ("core", 3), ("biceps", 5), ("triceps", 5)]),
    "full_b": ("Full Body B", [("hinge", 1), ("push_v", 1), ("pull_v", 1), ("lunge", 2), ("push_h", 3), ("core", 3), ("lateral_delt", 5), ("calves", 5)]),
    "push":   ("Push", [("push_h", 1), ("push_v", 1), ("push_h", 2), ("lateral_delt", 2), ("triceps", 3), ("triceps", 4)]),
    "pull":   ("Pull", [("pull_v", 1), ("pull_h", 1), ("pull_h", 2), ("rear_delt", 3), ("biceps", 3), ("biceps", 4), ("core", 5)]),
    "legs":   ("Legs", [("squat", 1), ("hinge", 1), ("lunge", 2), ("hamstring", 3), ("calves", 3), ("core", 4), ("quad_iso", 5)]),
    "upper":  ("Upper Body", [("push_h", 1), ("pull_h", 1), ("push_v", 2), ("pull_v", 2), ("push_h", 3), ("lateral_delt", 3), ("biceps", 4), ("triceps", 4)]),
    "lower":  ("Lower Body", [("squat", 1), ("hinge", 1), ("lunge", 2), ("hamstring", 3), ("calves", 3), ("core", 4), ("glute", 5)]),
}

# if a pattern has no usable exercise (equipment / injury), try these instead
FALLBACK = {
    "squat": ("glute", "hamstring"), "lunge": ("glute",), "hinge": ("glute", "hamstring"),
    "push_h": ("push_v",), "push_v": ("push_h",),
    "pull_v": ("pull_h",), "pull_h": ("pull_v", "rear_delt"),
}

SPLIT_LABEL = {
    ("full_a", "full_b"): "Full Body A/B",
    ("upper", "lower"): "Upper / Lower",
    ("push", "pull", "legs"): "Push / Pull / Legs",
}

# exercise id -> (1RM key, fraction of that 1RM)
LOAD_MAP = {
    "back_squat": ("squat", 1.0), "bench": ("bench", 1.0), "deadlift": ("deadlift", 1.0),
    "ohp": ("press", 1.0), "rdl": ("deadlift", 0.65),
}

MAIN_LABELS = {"squat": "squat", "bench": "bench", "deadlift": "deadlift", "press": "press"}

# gentle nudge so a second slot of the same pattern gets a different movement angle
VARIETY_BONUS = {"incline_db": 1.0}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _round_load(kg: float, step: float = 2.5) -> float:
    return round(round(kg / step) * step, 2)


def estimate_1rm(weight: float, reps: int) -> float:
    """Average of Epley and Brzycki; only meaningful for sets of up to ~12 reps."""
    if weight <= 0 or reps <= 0:
        return 0.0
    if reps == 1:
        return float(weight)
    epley = weight * (1 + reps / 30)
    brzycki = weight * 36 / (37 - reps) if reps < 37 else epley
    return round((epley + brzycki) / 2, 1)


def working_load(one_rep_max: float, reps: int, rpe: float, scale: float = 1.0) -> float:
    """Working weight for `reps` at `rpe`, via Epley inverted with reps-in-reserve."""
    rir = max(0.0, 10.0 - rpe)
    eff_reps = reps + rir
    w = one_rep_max * scale / (1 + eff_reps / 30)
    return _round_load(min(w, one_rep_max * scale * 0.95))


def readiness_factor(sleep_hours: Optional[float] = None, soreness: Optional[int] = None,
                     stress: Optional[int] = None) -> float:
    """1.0 = fully recovered; lower values trim volume and effort."""
    score = 1.0
    if sleep_hours is not None:
        score -= 0.35 if sleep_hours < 5.5 else 0.15 if sleep_hours < 7 else 0.0
    if soreness is not None:
        score -= 0.25 if soreness >= 4 else 0.1 if soreness == 3 else 0.0
    if stress is not None:
        score -= 0.2 if stress >= 4 else 0.05 if stress == 3 else 0.0
    return max(0.4, round(score, 2))


def _split_for(days: int, exp: str) -> List[str]:
    if days <= 2:
        return ["full_a", "full_b"]
    if days == 3:
        return ["full_a", "full_b", "full_a"] if exp == "beginner" else ["push", "pull", "legs"]
    if days == 4:
        return ["upper", "lower", "upper", "lower"]
    if days == 5:
        return ["upper", "lower", "full_a", "upper", "lower"] if exp == "beginner" \
            else ["push", "pull", "legs", "upper", "lower"]
    return ["push", "pull", "legs", "push", "pull", "legs"]


def _schedule_days(days: int) -> List[str]:
    table = {2: (0, 3), 3: (0, 2, 4), 4: (0, 1, 3, 4), 5: (0, 1, 2, 4, 5), 6: (0, 1, 2, 3, 4, 5)}
    return [DAY_NAMES[i] for i in table[days]]


def _usable(e: Ex, avail: Set[str], injuries: Set[str], cap: int) -> bool:
    return (
        all(q in avail for q in e.equip)
        and e.level <= cap
        and not (set(e.stress) & injuries)
    )


def _pick(pattern: str, priority: int, *, avail, injuries, cap, exp, goal, used_today, usage,
          orm_keys=frozenset()) -> Optional[Ex]:
    pool = [e for e in LIB if e.pattern == pattern and e.id not in used_today
            and _usable(e, avail, injuries, cap)]
    if not pool:
        return None

    def score(e: Ex) -> float:
        s = 10.0
        prim = e.equip[0] if e.equip else "bodyweight"
        s += EQUIP_PREF[goal].get(prim, 0.0)
        if exp == "beginner":
            s += {"machine": 1.0, "dumbbell": 1.0, "cable": 0.8, "barbell": -0.5}.get(prim, 0.0)
            s -= 0.4 * e.fatigue
        if priority <= 2 and e.kind == "compound":
            s += 2.0
        if priority >= 3 and e.kind == "isolation":
            s += 1.5
        if e.level == 3 and exp == "intermediate":
            s -= 1.0
        lm = LOAD_MAP.get(e.id)
        if lm and lm[0] in orm_keys and priority <= 2:
            s += 3.0      # the user gave a 1RM for this lift, so schedule it when allowed
        if priority >= 2:
            s += VARIETY_BONUS.get(e.id, 0.0)
        s -= usage[e.id] * (0.6 if priority == 1 else 1.5)
        return s

    pool.sort(key=lambda e: (-score(e), e.id))
    return pool[0]


def _pick_cardio(avail, injuries, goal, exp, usage) -> Optional[Ex]:
    order = {
        "fat_loss": ("c_bike", "c_rower", "c_elliptical", "c_treadmill", "c_walk"),
        "endurance": ("c_treadmill", "c_rower", "c_bike", "c_elliptical", "c_walk"),
    }.get(goal, ("c_bike", "c_treadmill", "c_elliptical", "c_rower", "c_walk"))
    by_id = {e.id: e for e in LIB if e.pattern == "cardio"}
    options = [by_id[i] for i in order if _usable(by_id[i], avail, injuries, 3)]
    if not options:
        return None
    # rotate through the options so the week is not identical every day
    options.sort(key=lambda e: (usage[e.id], order.index(e.id)))
    return options[0]


# --------------------------------------------------------------------------
# prescription
# --------------------------------------------------------------------------
def _reps_for(e: Ex, is_main: bool, gp: dict):
    if e.unit == "seconds":
        return (30, 45), "30-45 s"
    if e.unit == "meters":
        return (20, 40), "20-40 m"
    if is_main:
        lo, hi = gp["main"]
    elif e.kind == "isolation":
        lo, hi = gp["iso"]
    else:
        lo, hi = gp["acc"]
    return (lo, hi), f"{lo}-{hi}"


def _base_sets(exp: str, goal: str):
    main = {"beginner": 3, "intermediate": 3, "advanced": 4}[exp]
    if goal == "strength" and exp != "beginner":
        main += 1
    acc = {"beginner": 2, "intermediate": 3, "advanced": 3}[exp]
    return main, acc


def _prescribe(chosen: List[dict], wk: dict, ctx: dict) -> List[dict]:
    """Turn chosen exercises into week-specific prescriptions (with time estimates)."""
    gp, exp, goal = ctx["gp"], ctx["exp"], ctx["goal"]
    main_sets, acc_sets = ctx["main_sets"], ctx["acc_sets"]
    rf = ctx["readiness"]
    out = []
    for c in chosen:
        e: Ex = c["ex"]
        if e.kind == "cardio":
            minutes = c["cardio_min"]
            out.append({
                "exercise_id": e.id, "name": f'{e.name} - {c["cardio_style"]}', "pattern": "cardio",
                "muscles": [], "equipment": list(e.equip) or ["bodyweight"], "type": "cardio",
                "sets": 1, "reps": f"{minutes} min", "rest_sec": 0,
                "rpe": 6.0 if wk["deload"] else 7.0, "minutes": float(minutes),
            })
            continue

        is_main = c["priority"] == 1
        (lo, hi), reps_txt = _reps_for(e, is_main, gp)
        base = main_sets if is_main else acc_sets
        if wk["deload"]:
            sets = max(2, round(base * 0.6))
        else:
            sets = base + (1 if wk["week"] == 3 and is_main and exp != "beginner" else 0)
        sets += ctx["set_delta"]
        if rf < 0.75 and not is_main:
            sets -= 1
        if rf < 0.55 and is_main:
            sets -= 1
        sets = max(2, sets)

        rpe = gp["rpe"] + wk["rpe"] - (0.5 if exp == "beginner" else 0.0)
        if not is_main:
            rpe += 0.5
        if rf < 0.75:
            rpe -= 1.0
        rpe = round(min(9.5, max(5.0, rpe)) * 2) / 2
        if wk["deload"]:
            rpe = min(rpe, 6.0)

        rest_main, rest_acc, rest_iso = gp["rest"]
        if e.unit != "reps":
            rest = 45
        elif is_main:
            rest = rest_main
        elif e.kind == "isolation":
            rest = rest_iso
        else:
            rest = rest_acc
        rest = int(round(rest * ctx.get("rest_scale", 1.0)))

        work = 30 if e.unit != "reps" else min(60, 12 + 3 * hi)
        minutes = round(sets * (work + rest) / 60 + 1.0, 1)

        item = {
            "exercise_id": e.id, "name": e.name, "pattern": e.pattern, "muscles": list(e.muscles),
            "equipment": list(e.equip) or ["bodyweight"], "type": "main" if is_main else "accessory",
            "sets": sets, "reps": reps_txt, "rest_sec": rest, "rpe": rpe, "minutes": minutes,
        }
        lm = LOAD_MAP.get(e.id)
        if lm and ctx["one_rep_max"].get(lm[0]) and e.unit == "reps":
            mid = round((lo + hi) / 2)
            item["load_kg"] = working_load(ctx["one_rep_max"][lm[0]], mid, rpe, lm[1])
        out.append(item)
    return out


def _session_minutes(exercises: List[dict]) -> float:
    return round(6.0 + sum(x["minutes"] for x in exercises), 1)


# --------------------------------------------------------------------------
# main entry point
# --------------------------------------------------------------------------
def generate_plan(
    *,
    goal: str = "general",
    experience: str = "beginner",
    days_per_week: int = 3,
    session_minutes: int = 60,
    equipment: Optional[Iterable[str]] = None,   # canonical tags; None = fully equipped gym
    injuries: Iterable[str] = (),
    one_rep_max: Optional[Dict[str, float]] = None,
    readiness: Optional[Dict[str, float]] = None,
) -> dict:
    goal = goal if goal in GOALS else "general"
    exp = experience if experience in EXPERIENCE else "beginner"
    days = min(6, max(2, int(days_per_week)))
    budget = min(120, max(20, int(session_minutes)))
    avail: Set[str] = set(ALL_EQUIPMENT) if equipment is None else set(equipment)
    inj = {i for i in injuries if i in INJURY_AREAS}
    cap = LEVEL_CAP[exp]
    gp = GOAL_PARAMS[goal]
    notes: List[str] = []

    rdy = readiness or {}
    rf = readiness_factor(rdy.get("sleep_hours"), rdy.get("soreness"), rdy.get("stress"))
    if rf < 0.75:
        notes.append("Your recovery inputs look low, so volume and effort are reduced "
                     "(one set fewer on accessories, about 1 RPE easier). Re-generate when you feel fresh.")

    orm = {k: float(v) for k, v in (one_rep_max or {}).items() if v and float(v) > 0}
    if orm:
        notes.append("Working weights are estimates from your 1RMs. Start lighter if a load feels off, "
                     "and let the progression calculator take over after week 1.")

    main_sets, acc_sets = _base_sets(exp, goal)
    if exp == "beginner" and days >= 5:
        notes.append("Five or more days is a lot for a beginner. Three to four days with rest in between "
                     "usually gives better progress.")
    if inj:
        notes.append("Exercises that load your " + ", ".join(sorted(i.replace("_", " ") for i in inj))
                     + " were left out where possible.")

    split = _split_for(days, exp)
    day_names = _schedule_days(days)

    ctx = dict(gp=gp, exp=exp, goal=goal, main_sets=main_sets, acc_sets=acc_sets,
               readiness=rf, one_rep_max=orm, set_delta=0)

    usage: Counter = Counter()
    missing_patterns: Set[str] = set()
    substitutions: List[str] = []
    sessions = []          # chosen exercises per day (before prescription)

    for idx, key in enumerate(split):
        title, slots = TEMPLATES[key]
        used_today: Set[str] = set()
        chosen: List[dict] = []
        for pattern, priority in slots:
            kw = dict(avail=avail, injuries=inj, cap=cap, exp=exp, goal=goal,
                      used_today=used_today, usage=usage, orm_keys=frozenset(orm))
            ex = _pick(pattern, priority, **kw)
            if ex is None:
                for alt in FALLBACK.get(pattern, ()):
                    ex = _pick(alt, priority, **kw)
                    if ex:
                        substitutions.append(f"{pattern.replace('_', ' ')} -> {ex.name}")
                        break
            if ex is None:
                if priority <= 3 and not any(e.pattern == pattern and _usable(e, avail, inj, cap) for e in LIB):
                    missing_patterns.add(pattern)
                continue
            used_today.add(ex.id)
            usage[ex.id] += 1
            chosen.append({"ex": ex, "priority": priority})

        if gp["cardio"] > 0:
            c = _pick_cardio(avail, inj, goal, exp, usage)
            if c:
                usage[c.id] += 1
                intervals = goal == "fat_loss" and exp != "beginner" and "knee" not in inj
                chosen.append({
                    "ex": c, "priority": 2 if goal in ("fat_loss", "endurance") else 4,
                    "cardio_min": gp["cardio"],
                    "cardio_style": "30s hard / 60s easy intervals" if intervals
                    else "steady pace, able to talk in full sentences",
                })
        sessions.append({"key": key, "title": title, "day": day_names[idx], "chosen": chosen})

    # ---- fit every session into the time budget (judged on the peak week) ----
    peak = WEEKS[2]
    trimmed = False
    for s in sessions:
        chosen = s["chosen"]
        while _session_minutes(_prescribe(chosen, peak, ctx)) > budget:
            droppable = [i for i, c in enumerate(chosen) if c["priority"] >= 2]
            if not droppable:
                break
            drop = max(droppable, key=lambda i: (chosen[i]["priority"], i))
            chosen.pop(drop)
            trimmed = True
    # still too long? take sets off everywhere, but never below 2
    guard = 0
    while guard < 2 and any(_session_minutes(_prescribe(s["chosen"], peak, ctx)) > budget for s in sessions):
        ctx["set_delta"] -= 1
        trimmed = True
        guard += 1
    # last resort: very short sessions can't hold three heavy lifts - keep at least two
    dropped_main = False
    for s in sessions:
        chosen = s["chosen"]
        while _session_minutes(_prescribe(chosen, peak, ctx)) > budget:
            lifts = [i for i, c in enumerate(chosen) if c["ex"].kind != "cardio"]
            if len(lifts) <= 2:
                break
            chosen.pop(lifts[-1])
            dropped_main = True
            trimmed = True
    if any(_session_minutes(_prescribe(s["chosen"], peak, ctx)) > budget for s in sessions):
        ctx["rest_scale"] = 0.6      # very short session: shorten rests as a final measure
        trimmed = True
        notes.append("Rest periods were shortened to fit your time limit. Expect these to feel harder.")
    if trimmed:
        notes.append(f"Sessions were trimmed to fit {budget} minutes; the lowest-priority "
                     "accessories were dropped first.")
    if dropped_main:
        notes.append(f"{budget} minutes is tight for this goal, so each session has fewer main lifts. "
                     "Add time or a day per week if you want full coverage.")

    if missing_patterns:
        needs = {
            "pull_v": "a pull-up bar, cable station or resistance bands",
            "pull_h": "dumbbells, a cable station or resistance bands",
            "push_h": "dumbbells, a bench or resistance bands",
            "push_v": "dumbbells or resistance bands",
            "squat": "dumbbells, a leg press or a bench",
            "hinge": "dumbbells, a kettlebell or a barbell",
            "lunge": "dumbbells or a bench",
        }
        for p in sorted(missing_patterns):
            hint = needs.get(p)
            notes.append(f"No safe/available {p.replace('_', ' ')} exercise with the current equipment"
                         f"{' - ' + hint + ' would unlock it' if hint else ''}.")
    if substitutions:
        notes.append("Substitutions made: " + "; ".join(sorted(set(substitutions))) + ".")

    # ---- build the four weeks ----
    weeks_out = []
    coverage: Dict[str, int] = defaultdict(int)
    for wk in WEEKS:
        wk_sessions = []
        for s in sessions:
            exs = _prescribe(s["chosen"], wk, ctx)
            wk_sessions.append({
                "day": s["day"], "name": s["title"], "est_minutes": _session_minutes(exs),
                "warmup": "5-6 min easy cardio + mobility, then 2 light ramp-up sets of your first lift.",
                "exercises": [{k: v for k, v in x.items() if k != "minutes"} for x in exs],
            })
            if wk["week"] == 2:
                for x in exs:
                    for m in x["muscles"]:
                        coverage[m] += x["sets"]
        base_rpe = gp["rpe"] + wk["rpe"] - (0.5 if exp == "beginner" else 0.0)
        weeks_out.append({
            "week": wk["week"], "label": wk["label"], "note": wk["note"],
            "rpe_target": round(min(9.5, max(5.0, base_rpe)) * 2) / 2,
            "sessions": wk_sessions,
        })

    split_label = SPLIT_LABEL.get(tuple(dict.fromkeys(split)), "Custom split")
    avg_minutes = round(sum(x["est_minutes"] for x in weeks_out[1]["sessions"]) / len(sessions), 0)

    return {
        "summary": {
            "goal": goal, "experience": exp, "days_per_week": days, "session_minutes": budget,
            "split": split_label, "avg_session_minutes": avg_minutes,
            "readiness_factor": rf, "injuries": sorted(inj),
        },
        "schedule": [{"day": s["day"], "session": s["title"]} for s in sessions],
        "weeks": weeks_out,
        "weekly_sets_by_muscle": dict(sorted(coverage.items(), key=lambda kv: -kv[1])),
        "notes": notes,
        "disclaimer": DISCLAIMER,
    }


# --------------------------------------------------------------------------
# progression engine (double progression)
# --------------------------------------------------------------------------
def next_load(
    *,
    weight: float,
    reps_per_set: Sequence[int],
    target_min: int,
    target_max: int,
    rpe: Optional[float] = None,
    lower_body: bool = False,
) -> dict:
    """Decide what to do next time for one exercise.

    Double progression: stay at a weight until every set reaches the top of the
    rep range at a sensible effort, then add load and drop back to the bottom.
    """
    reps = [int(r) for r in reps_per_set if int(r) >= 0]
    if not reps:
        raise ValueError("reps_per_set must contain at least one set")
    if target_min > target_max:
        target_min, target_max = target_max, target_min

    increment = 5.0 if lower_body else 2.5
    if weight < 20:
        increment = min(increment, 1.25)

    best_e1rm = max((estimate_1rm(weight, r) for r in reps if 0 < r <= 12), default=0.0)
    all_top = all(r >= target_max for r in reps)
    all_min = all(r >= target_min for r in reps)

    if all_top:
        if rpe is not None and rpe > 8.5:
            action, nxt = "hold", weight
            target = target_max
            msg = "You reached the top of the range, but it was very hard. Repeat this weight and aim for an easier effort before adding load."
        else:
            action, nxt = "increase", _round_load(weight + increment, 1.25 if weight < 20 else 2.5)
            target = target_min
            msg = f"Every set reached {target_max} reps. Add {increment:g} kg and start again at {target_min} reps."
    elif all_min:
        action, nxt = "hold", weight
        target = min(target_max, min(reps) + 1)
        msg = f"Good work. Keep {weight:g} kg and try to get every set to {target}+ reps next time."
    else:
        shortfall = target_min - min(reps)
        if shortfall >= 3 or (rpe is not None and rpe >= 10):
            action = "decrease"
            nxt = _round_load(weight * 0.9, 1.25 if weight < 20 else 2.5)
            target = target_min
            msg = f"That was too heavy. Drop to {nxt:g} kg and rebuild from {target_min} reps."
        else:
            action, nxt = "hold", weight
            target = target_min
            msg = f"Slightly short of {target_min} reps. Repeat {weight:g} kg, rest a little longer between sets."

    return {
        "action": action, "next_weight_kg": nxt, "next_rep_target": target,
        "estimated_1rm_kg": best_e1rm, "message": msg,
    }
