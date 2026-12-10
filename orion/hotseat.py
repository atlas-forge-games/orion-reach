"""Two local human seats sharing one campaign clock and stable empire IDs."""
from copy import deepcopy
from dataclasses import dataclass, field

from .empires import PLAYER, RIVAL
from .races import RACES

HUMANS = (PLAYER, RIVAL)
HISTORY_LIMIT = 80


@dataclass
class Seat:
    system: int
    history: list[str] = field(default_factory=list)


@dataclass
class Hotseat:
    seats: dict[str, Seat]
    active: str = PLAYER
    waiting: bool = True

    @property
    def seat(self):
        return self.seats[self.active]

    def record(self, turn, owners, message):
        line = f"T{turn}  {' '.join(message.split())}"[:400]
        for owner in set(owners).intersection(self.seats):
            history = self.seats[owner].history
            history.append(line)
            del history[:-HISTORY_LIMIT]

    @classmethod
    def from_dict(cls, data, game):
        if (not isinstance(data, dict) or set(data) != {"active", "waiting", "seats"}
                or data["active"] not in HUMANS or type(data["waiting"]) is not bool
                or not isinstance(data["seats"], dict) or set(data["seats"]) != set(HUMANS)
                or game.opponent is None or game.is_observer or game.victory_conditions != ("conquest",)):
            raise ValueError("Invalid hot-seat campaign")
        seats = {}
        for owner, row in data["seats"].items():
            if (not isinstance(row, dict) or set(row) != {"system", "history"}
                    or type(row["system"]) is not int or not 0 <= row["system"] < len(game.systems)
                    or not isinstance(row["history"], list) or len(row["history"]) > HISTORY_LIMIT
                    or any(not isinstance(line, str) or len(line) > 400 or not line.isprintable()
                           for line in row["history"])):
                raise ValueError("Invalid hot-seat player data")
            seats[owner] = Seat(row["system"], list(row["history"]))
        return cls(seats, data["active"], data["waiting"])


def new_campaign(first, second, size="Standard", computers=0, seed=None):
    from .model import new_game, RuleError
    if first not in RACES or second not in RACES or first == second:
        raise RuleError("Choose two different civilizations.")
    if type(computers) is not int or not 0 <= computers <= len(RACES)-2:
        raise RuleError("Choose a valid number of computer empires.")
    game = new_game(RACES[first].default_empire, size, seed, race_id=first, rival_race_id=second,
                    rival_count=computers+1, fog_of_war=True, victory_conditions=("conquest",))
    game.hotseat = Hotseat({PLAYER: Seat(0), RIVAL: Seat(game.opponent.home_system)})
    return game


def ready(game):
    from .model import RuleError
    if not game.hotseat.waiting or game.result:
        raise RuleError("No handoff is waiting.")
    game.hotseat.waiting = False


def require_seat(game, owner):
    from .model import RuleError
    if (game.hotseat is None or game.hotseat.waiting or game.hotseat.active != owner or game.result):
        raise RuleError("This seat is not taking orders.")


def living_seats(game):
    from .treasury import bankrupt
    return [owner for owner in HUMANS if game.colony_systems(owner) and not bankrupt(game, owner)]


def finish_seat(game, owner):
    """The first handoff only seals orders. Commit a shared tick once, after the last seat."""
    require_seat(game, owner)
    if owner == PLAYER and RIVAL in living_seats(game):
        game.hotseat.active = RIVAL
        game.hotseat.waiting = True
        return game

    # Resolve on a copy: an interrupted simulation can be retried from the same
    # seat without charging income twice or replaying partially executed orders.
    next_game = deepcopy(game)
    before = {who: (game.treasury_for(who), game.resources_for(who)) for who in HUMANS}
    next_game._advance_shared_round()
    for who in HUMANS:
        credits, resources = before[who]
        next_game.hotseat.record(next_game.turn, (who,),
                                 f"Treasury {next_game.treasury_for(who)-credits:+} CR  ·  "
                                 f"Stockpile {next_game.resources_for(who)-resources:+} RES")
    next_game.hotseat.active = next(iter(living_seats(next_game)), PLAYER)
    next_game.hotseat.waiting = True
    return next_game
