"""Two local human seats sharing one campaign clock and stable empire IDs."""
from copy import deepcopy
from dataclasses import dataclass, field

from .empires import EMPIRE_IDS, PLAYER, RIVAL
from .coalitions import Dispatch, parse_dispatches
from .designs import ShipDesign, parse_library
from .hotseat_commands import NEWS_CURSORS, counterpart
from .races import RACES

HUMANS = (PLAYER, RIVAL)
HISTORY_LIMIT = 80


@dataclass
class Seat:
    system: int
    history: list[str] = field(default_factory=list)
    planet: int | None = None
    greeted: list[str] = field(default_factory=list)
    unread: int = 0


@dataclass
class Hotseat:
    seats: dict[str, Seat]
    active: str = PLAYER
    waiting: bool = True
    other_designs: list[ShipDesign] = field(default_factory=list)
    other_dispatches: list[Dispatch] = field(default_factory=list)
    other_cursors: dict[str, int] = field(default_factory=dict)

    # Runtime perspective only. The save writer always restores original IDs.
    reversed = False

    def identity(self, owner):
        return counterpart(owner) if self.reversed else owner

    @property
    def seat(self):
        return self.seats[self.active]

    def record(self, turn, owners, message):
        line = f"T{turn}  {' '.join(message.split())}"[:400]
        for owner in set(owners).intersection(self.seats):
            seat = self.seats[self.identity(owner)]
            history = seat.history
            seat.unread = min(seat.unread+1, HISTORY_LIMIT)
            history.append(line)
            del history[:-HISTORY_LIMIT]

    def validate_news(self, game):
        limits = {
            "tombs": game.turn, "raids": game.next_raid_id-1,
            "sensors": game.next_sensor_report_id-1, "discoveries": len(game.exploration.discoveries),
            "encounters": game.encounters.next_event_id-1, "specialists": len(game.specialists.events),
            "relics": len(game.black_holes.events), "council": game.council.next_event_id-1,
            "diplomacy": self.other_dispatches[-1].id if self.other_dispatches else 0,
        }
        if any(value > limits[key] for key, value in self.other_cursors.items()):
            raise ValueError("Invalid second-player news cursor")
        if any(other not in game.owners for seat in self.seats.values() for other in seat.greeted):
            raise ValueError("Unknown first-contact greeting")

    @classmethod
    def from_dict(cls, data, game, version=70):
        keys = {"active", "waiting", "seats"}
        seat_keys = {"system", "history"}
        if version >= 70:
            keys.update(("other_designs", "other_dispatches", "other_cursors"))
            seat_keys.update(("planet", "greeted", "unread"))
        if (not isinstance(data, dict) or set(data) != keys
                or data["active"] not in HUMANS or type(data["waiting"]) is not bool
                or not isinstance(data["seats"], dict) or set(data["seats"]) != set(HUMANS)
                or game.opponent is None or game.is_observer or set(game.victory_conditions)-{"conquest", "race"}
                or version < 70 and game.victory_conditions != ("conquest",)):
            raise ValueError("Invalid hot-seat campaign")
        seats = {}
        for owner, row in data["seats"].items():
            if (not isinstance(row, dict) or set(row) != seat_keys
                    or type(row["system"]) is not int or not 0 <= row["system"] < len(game.systems)
                    or not isinstance(row["history"], list) or len(row["history"]) > HISTORY_LIMIT
                    or any(not isinstance(line, str) or len(line) > 400 or not line.isprintable()
                           for line in row["history"])):
                raise ValueError("Invalid hot-seat player data")
            planet, greeted = row.get("planet"), row.get("greeted", [])
            unread = row.get("unread", len(row["history"]))
            if (planet is not None and (type(planet) is not int or not -1_000_000 <= planet < game.systems[row["system"]].planets)
                    or not isinstance(greeted, list) or any(o not in EMPIRE_IDS or o == owner for o in greeted)
                    or len(greeted) != len(set(greeted)) or type(unread) is not int or not 0 <= unread <= len(row["history"])):
                raise ValueError("Invalid private seat selection or reports")
            seats[owner] = Seat(row["system"], list(row["history"]), planet, list(greeted), unread)
        designs = parse_library(data.get("other_designs", []), version)
        cursors = data.get("other_cursors", {})
        if (not isinstance(cursors, dict) or set(cursors)-NEWS_CURSORS.keys() or
                any(type(v) is not int or not 0 <= v <= 1_000_000_000 for v in cursors.values())):
            raise ValueError("Invalid private news cursor")
        dispatches = parse_dispatches(data.get("other_dispatches", []), cursors.get("diplomacy", 0), game.turn, version)
        return cls(seats, data["active"], data["waiting"], designs, dispatches, dict(cursors))


def new_campaign(first, second, size="Standard", computers=0, seed=None, *, first_name=None, second_name=None,
                 with_encounters=True, fog_of_war=True, victory_conditions=("conquest",)):
    from .model import new_game, RuleError, _name
    if first not in RACES or second not in RACES or first == second:
        raise RuleError("Choose two different civilizations.")
    if type(computers) is not int or not 0 <= computers <= len(RACES)-2:
        raise RuleError("Choose a valid number of computer empires.")
    first_name = RACES[first].default_empire if first_name is None else first_name
    second_name = RACES[second].default_empire if second_name is None else second_name
    if isinstance(first_name, str) and isinstance(second_name, str):
        first_name, second_name = first_name.strip(), second_name.strip()
    if not _name(first_name) or not _name(second_name):
        raise RuleError("Enter an empire name for each player.")
    if set(victory_conditions)-{"conquest", "race"}:
        raise RuleError("Choose a local victory condition.")
    game = new_game(first_name, size, seed, race_id=first, rival_race_id=second,
                    rival_count=computers+1, fog_of_war=fog_of_war, victory_conditions=victory_conditions,
                    with_encounters=with_encounters)
    game.opponent.name = second_name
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
    if game.hotseat.reversed:
        from .hotseat_commands import canonical
        game = canonical(game)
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
