"""Present the active empire to the existing single-player screens.

Only the second human needs a different perspective. Change it at a handoff,
never during rendering. Stars, worlds, ships and queued orders keep their IDs.
Saves and shared turn resolution always use the original campaign perspective.
"""
from copy import copy, deepcopy
from dataclasses import fields, is_dataclass, replace

from .empires import PLAYER, RIVAL, relation_key

# These fields hold empire IDs in the campaign's typed records and saved surveys.
# Names, messages, ship designs, species, technology and numeric IDs are data.
EMPIRE_FIELDS = frozenset((
    'owner', 'outpost_owner', 'builder', 'observer', 'visitor', 'recovered_by',
    'claimed_by', 'remnant_owner', 'defender', 'attacker', 'target_owner', 'target',
    'sender', 'recipient', 'promisor', 'beneficiary', 'coalition_target', 'winner',
    'initiator', 'active_owner',
))
EMPIRE_LISTS = frozenset(('known_by', 'observers', 'notified_owners', 'welcomed'))
EMPIRE_MAPS = frozenset((
    'statistics', 'system_integration', 'megastructure_history', 'tribute_ready',
    'hyperlane_surveys', 'final_turns', 'investments', 'trophies', 'willing', 'known',
    'next_visit', 'broken_promises', 'honoured_promises', 'last_breach', 'last_defeat',
    'coercion', 'weights',
))
# The solo interface has one read cursor per news source. Each seat needs its own.
NEWS_CURSORS = {
    'tombs': ('', 'news_read_turn'), 'raids': ('', 'raid_news_read'),
    'sensors': ('', 'sensor_news_read'), 'diplomacy': ('', 'diplomatic_news_read'),
    'discoveries': ('exploration', 'news_read'), 'encounters': ('encounters', 'news_read'),
    'specialists': ('specialists', 'news_read'), 'relics': ('black_holes', 'news_read'),
    'council': ('council', 'news_read'),
}


def counterpart(owner):
    if owner == PLAYER:
        return RIVAL
    return PLAYER if owner == RIVAL else owner


def _copy_field(key, value):
    if key in EMPIRE_FIELDS:
        return counterpart(value)
    if key in EMPIRE_LISTS:
        return [counterpart(owner) for owner in value]
    if key == 'other_diplomacy':
        return {relation_key(*(counterpart(o) for o in pair.split('|'))): _copy_record(state)
                for pair, state in value.items()}
    if key in EMPIRE_MAPS:
        return {counterpart(owner): deepcopy(item) for owner, item in value.items()}
    if key == 'ballots':
        return {counterpart(owner): counterpart(vote) for owner, vote in value.items()}
    return _copy_record(value)


def _copy_record(value):
    if is_dataclass(value):
        return replace(value, **{f.name: _copy_field(f.name, getattr(value, f.name)) for f in fields(value)})
    if isinstance(value, dict):  # Survey snapshots contain ordinary world dictionaries.
        return {k: _copy_field(k, v) for k, v in value.items()}
    if isinstance(value, list):
        return [_copy_record(v) for v in value]
    return value


def remember_selection(game):
    local = game.hotseat
    if not local.waiting and local.identity(PLAYER) == local.active:
        local.seat.system = game.selected_system
        local.seat.planet = game.selected_planet


def select_saved_location(game):
    seat = game.hotseat.seats[game.hotseat.identity(PLAYER)]
    game.selected_system, game.selected_planet = seat.system, seat.planet
    if seat.planet is not None and seat.planet < 0 and not any(
            s.habitat and s.habitat.id == seat.planet and s.system_id == seat.system for s in game.ships):
        game.selected_planet = None


def other_perspective(game):
    """Make an independent view. Applying this twice restores canonical ownership."""
    alternate = copy(game)  # Preserve the campaign's balance profile.
    for field in fields(game):
        value = getattr(game, field.name)
        setattr(alternate, field.name, deepcopy(value) if field.name == 'hotseat' else _copy_field(field.name, value))
    alternate.__dict__.pop('_frame_queries', None)
    local = alternate.hotseat
    other = alternate.opponent
    old_home = game.home_location()
    new_home = other.home_system, other.home_planet
    other.home_system, other.home_planet = old_home
    local.reversed = not game.hotseat.reversed
    if local.reversed:
        alternate._view_home = new_home
        local._other_events, other.events = other.events, []
    else:
        alternate.__dict__.pop('_view_home', None)
        other.events = local.__dict__.pop('_other_events', [])
    alternate.empire_name, other.name = other.name, alternate.empire_name
    for key in ('race_id', 'credits', 'resources', 'research', 'technology'):
        current = getattr(alternate, key)
        setattr(alternate, key, getattr(other, key))
        setattr(other, key, current)
    alternate.designs, local.other_designs = local.other_designs, alternate.designs
    alternate.diplomatic_news, local.other_dispatches = local.other_dispatches, alternate.diplomatic_news
    cursors = {}
    for key, (section, attr) in NEWS_CURSORS.items():
        record = getattr(alternate, section) if section else alternate
        cursor = getattr(record, attr)
        if cursor:
            cursors[key] = cursor
        setattr(record, attr, local.other_cursors.get(key, 0))
    local.other_cursors = cursors
    intel = alternate.exploration
    intel.scanned_player, intel.scanned_rival = intel.scanned_rival, intel.scanned_player
    for guardian in alternate.guardians:
        guardian.known_player, guardian.known_rival = guardian.known_rival, guardian.known_player
    select_saved_location(alternate)
    return alternate


def canonical(game):
    remember_selection(game)
    return other_perspective(game) if game.hotseat.reversed else game
