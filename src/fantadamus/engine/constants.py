"""Every starting value the method marks (start), with where it comes from (design C8).

Calibration from the decision log (method §A8) changes this file and nothing else.
"""

from __future__ import annotations

from typing import NamedTuple

# Availability (R3.2 to R3.4, design C5)
P_START_STARTER = 0.90  # an outlet lists him among the starters
P_START_BENCH = 0.05  # an outlet lists him on the bench, or doesn't mention him
# How often a player who doesn't start comes on, by his kind of cameo (mvp-cameos R1): a flat one, with a
# rating, p_cameo = share * (1 - p_start); a priced one, at all, and then rated as method A4 prices him.
CAMEO_SHARE = 0.239  # flat: calibrated 2026-11-24 on rounds 11 and 12, see docs/calibration-log.md
CAMEO_SHARE_PRICED = (
    0.5  # priced (forwards, attacking midfielders): the starting value, it waits for evidence
)
DISPUTED_SPREAD = 0.30  # outlets at least this far apart mark him disputed
CONTESTED_PERCENT = (31, 69)  # two of one role between these, making 100, are in a ballottaggio (the sheets'
# defaults, 90 and 30 or 95 and 5, also make 100, and would pair every starter with every bench player)
START_MAP: tuple[tuple[float, float], ...] = (  # the outlets' consensus to p_start, by straight lines between
    # these knots (mvp-recalibrate R2, design C2): calibrated 2026-11-12 on rounds 10 and 11, see
    # docs/calibration-log.md
    (0.0, 0.0),
    (0.007, 0.015),
    (0.169, 0.063),
    (0.249, 0.085),
    (0.326, 0.196),
    (0.44, 0.376),
    (0.553, 0.594),
    (0.647, 0.619),
    (0.747, 0.739),
    (0.856, 0.827),
    (0.913, 0.925),
    (1.0, 1.0),
)
START_MAP_WEIGHT = 20  # a bucket's rate of starting shrinks toward its mean consensus with the weight of 20
MINIMUM_SAMPLE = {  # below these, a value isn't proposed (mvp-recalibrate R5.2, design C6)
    "starting": 300,  # players whose start is known
    "cameos": 200,  # players who didn't start and could have come on
    "penalties": 30,  # penalties, or team matches for the rate
    "cards": 300,  # games, for each role
    "scoring": 500,  # started outfield players whose goals are known
    "clean_sheets": 100,  # started keepers whose clean sheet is known
    "ratings": 1500,  # rated players with the league's rating (mvp-sources C6)
}

# Many sources, compared (mvp-collect R5.3, design C12)
ODDS_DISPUTED_SPREAD = 0.10  # odds pages' de-margined 1X2 at least this far apart are disputed

# Team xG from the betting lines (R5.2, R5.3, method §A4 and §A5, design C7)
DIXON_COLES_RHO = -0.10  # the low-score correction; negative adds 0-0 and 1-1 draws
MAX_GOALS = 10  # a team's goals counted up to this in the 1X2
XG_RANGE = (0.20, 4.00)  # the team xG searched
TEAM_FORM_WEIGHT = 12  # regressed team form weighs n / (n + 12) matches, without odds

# The outfield model (R9, method §A4; every role: mvp-roles R2)
VOTE_BASELINE = 6.0  # an outfield player's expected vote before his own ratings count
VOTE_WEIGHT = 10  # k_vote: his average counts n / (n + 10) of rated appearances
FIXTURE_EFFECT = 0.3  # the vote moves 0.3 x (P(win) - P(loss)), for a role whose values below are 0
# What each goal a starter's team concedes takes from his vote, and what each goal it scores adds beyond
# his own goals' lift, by Classic role, measured from his club's usual (mvp-scoreline C1). A keeper's is
# KEEPER_BETA. A role whose values are set drops FIXTURE_EFFECT (the owner's amendment of 2026-12-01).
# The defenders': calibrated 2026-12-01 on rounds 1 to 13, see docs/calibration-log.md; the midfielders'
# and forwards' fail their checks, and stay at 0.
CONCEDED_VOTE_D = 0.310
CONCEDED_VOTE_C = 0.0
CONCEDED_VOTE_A = 0.0
SCORED_VOTE_D = 0.112
SCORED_VOTE_C = 0.0
SCORED_VOTE_A = 0.0
SHARE_WEIGHT = 15  # W: shares shrink toward the prior with the weight of 15 team goals
DEFENDER_SHARE_WEIGHT = 25  # and a defender's with 25


class RolePriors(NamedTuple):
    goal: float  # goal share
    assist: float  # assist share
    minutes: float  # minutes share if he starts
    priced_cameo: bool  # an attacker's cameo is priced; anyone else's is CAMEO_FLAT


ROLE_PRIORS = {  # by first Mantra role (mvp-roles R2.1)
    "Pc": RolePriors(0.30, 0.11, 0.85, True),  # centre-forward
    "A": RolePriors(0.20, 0.11, 0.85, True),  # second striker
    "W": RolePriors(0.15, 0.11, 0.85, True),  # wide forward
    "T": RolePriors(0.15, 0.11, 0.80, True),  # attacking midfielder
    "C": RolePriors(0.06, 0.08, 0.85, False),  # central midfielder; 0.85 minutes: the method gives none
    "M": RolePriors(0.06, 0.08, 0.85, False),  # holding midfielder; likewise
    "E": RolePriors(0.04, 0.08, 0.85, False),  # wing-back; likewise
    "Dd": RolePriors(0.03, 0.06, 0.95, False),  # full-back
    "Ds": RolePriors(0.03, 0.06, 0.95, False),
    "Dc": RolePriors(0.05, 0.02, 0.95, False),  # centre-back
    "B": RolePriors(0.05, 0.02, 0.95, False),
}
USUAL_MANTRA_ROLE = {"A": "A", "C": "C", "D": "Dc"}  # by Classic role, when his Mantra role is unknown (R2.2)
MINUTES_CAMEO = 0.28  # an attacker's minutes share if he comes on
PENALTY_RATE = 0.15  # P(his team gets a penalty) per match
PENALTY_CONVERSION = 0.78
PENALTY_SAVED_SHARE = (
    0.80  # of the penalties missed, how many the keeper saved (mvp-rules C3); 7 of 8 this season
)
RED_RATE = {"P": 0.001, "D": 0.005, "C": 0.003, "A": 0.002}  # red cards per rated game, by role
OWN_GOAL_RATE = {"P": 0.001, "D": 0.005, "C": 0.001, "A": 0.001}  # own goals per rated game, by role
DECISIVE_GOAL_SHARE = 0.20  # of a team's goals, how many win or draw the match, from the odds model
SET_PIECE_ASSIST_SHARE = 0.25  # of assists, how many come from set pieces
YELLOW_PRIOR = 0.116  # yellow cards per outfield appearance, before his own count: calibrated 2026-11-12
YELLOW_WEIGHT = 10  # appearances' weight of that prior
CAMEO_GOAL_VOTE = 6.8  # the vote of a cameo with a goal, before the league's goal value
CAMEO_RATED = 0.6  # a cameo without a goal gets a rating this often
CAMEO_RATING = 5.75  # and is worth this
CAMEO_FLAT = 5.5  # anyone else's cameo (method §A4)

# The keeper model (method §A6; mvp-roles R3)
KEEPER_BETA = 0.35  # a goal conceded costs his rating this much
KEEPER_SKILL_WEIGHT = 9  # his skill counts n / (n + 9) of rated appearances
LEAGUE_GOALS_PER_MATCH = 1.3  # each team's goals per match, before the table has any

# The simulation (mvp-lineup C7, method §A7)
SIMULATIONS = 10_000  # rounds simulated for a lineup
SIMULATION_SEED = 2026  # any fixed number: the same facts give the same lineup (mvp-lineup R4.6)
CAPTAIN_CANDIDATES = (
    5  # a lineup's captain and vice come from its starters with the highest keys (mvp-rules C6)
)
VOTE_NOISE = 0.6  # the spread of an outfield starter's vote around what's expected
KEEPER_VOTE_NOISE = 0.75  # and of a keeper's
GOAL_VOTE_LIFT = (
    0.85  # what a goal adds to the scorer's vote; with it, method §A9 test 5's +2.5 and +1.5 hold
)
THRESHOLDS_SHOWN = 6  # at least this many thresholds get a chance in the answer
DOUBTFUL_BELOW = 0.8  # a starter less likely than this to start is named as doubtful

# The answer (R10.2, method §A7)
COIN_FLIP = 0.15  # a margin below this is a coin flip
CLEAR = 0.5  # above this, clear; in between, a lean

# Freshness (R7.3): how long a fact counts, and the tighter target within a day of the match
FRESH_FOR_HOURS = {
    "probable_lineups": 12,
    "match_odds": 24,
    "player_season": 48,  # a round's ratings count before the next round (mvp-roles R1.4)
    "team_season": 7 * 24,
    "penalty_takers": 48,  # read daily, so that a change is noticed (mvp-lineup R10.3)
    "fixtures": 7 * 24,
    # The new sources' (mvp-sources R7.1): tighter near a match, when a midweek kickoff may have moved or a
    # player's return changed
    "other_fixtures": 7 * 24,
    "injuries": 24,
    "suspensions": 24,
}
FRESH_NEAR_MATCH_HOURS = {
    "probable_lineups": 3,
    "match_odds": 6,
    "other_fixtures": 24,
    "injuries": 12,
    "suspensions": 12,
}
NEAR_MATCH_HOURS = 24

# The raters' bias (mvp-sources C7, open point 2 approved 2026-11-12), (start)
RATER_BIAS_SHOWN = 0.25  # a desk's bias, either way, from which a claim is shown
RATER_BIAS_MATCHES = 5  # over at least this many matches all three desks rated

# Alerts (mvp-alerts C3, C4), (start)
ALERT_CHARACTERS = 240  # the most of a notification's text a Mac shows once it's opened
ALERT_WINDOW_HOURS = 24  # a check runs only this close to a round's deadline
ALERT_SECONDS = 10  # the most a check may add to a scheduled run, in CPU seconds

# Rest days (mvp-sources C3), (start)
EUROPEAN_WEEK_DAYS = (
    3  # a European match this many days or fewer before or after a Serie A one: a European week
)

# The match card (mvp-cards R4.4, design C4), (start)
USUAL_SHARE = 0.7  # rated in at least this share of his club's matches: he usually starts
ROTATION_P_START = 0.6  # a usual starter below this chance of starting is a rotation risk
SCORERS = 5  # the likeliest scorers a card names
