"""Saved discoveries and fog-aware diplomatic and frontier dispatches."""

from dataclasses import dataclass
from . import raiding, tomb_worlds, black_holes, hyperlanes, encounters, exploration


@dataclass(frozen=True)
class NewsEntry:
    turn: int
    system_id: int | None
    planet_id: int | None
    category: str
    headline: str
    detail: str
    order: int = 0


def entries(game):
    rows = [NewsEntry(t.awakened_turn, t.system_id, t.planet_id, "REMNANT AWAKENING",
                      tomb_worlds.headline(game, t), tomb_worlds.outcome_text(game, t))
            for t in tomb_worlds.news(game)]
    rows += [NewsEntry(r.turn, r.system_id, r.planet_id, "VARKESH RAID",
                       raiding.headline(game, r), raiding.outcome_text(game, r), r.id)
             for r in raiding.news(game)]
    rows += [NewsEntry(r.turn, r.system_id, None, "HOSTILE SENSOR CONTACT",
                      f"Hostile fleet detected near {game.system_name(r.system_id)}.",
                      f"{game.empire_name_for(r.owner)} · "+(f"{r.count} ships" if r.count is not None else "Ship count unknown")+
                      ". Open the galaxy sensor overlay for the latest contact positions.", r.id)
             for r in game.sensor_reports if r.observer == "player"]
    rows += [NewsEntry(e.turn, None, None, "EMPIRE ACTIVITY", game.empire_name_for(e.owner), e.message, e.id)
             for e in game.observer_events]
    rows += [NewsEntry(e.turn, None, None, "GALACTIC COUNCIL", "The Galactic Council", e.message, e.id)
             for e in game.council.events]
    rows += [NewsEntry(e.turn, e.system_id, None, "LEGENDARY RELIC" if e.kind == "recovered" else "BLACK HOLE",
                      black_holes.headline(game, e), black_holes.detail(game, e), e.id)
             for e in black_holes.events(game)]
    rows += [NewsEntry(e.turn, None, None, "SPECIALISTS", "Specialist dispatch", e.message, i+1)
             for i, e in enumerate(game.specialists.events) if e.owner == "player" or game.is_observer]
    rows += [NewsEntry(e.turn, None, None, 'DIPLOMACY', 'Diplomatic dispatch', e.message, e.id)
             for e in game.diplomatic_news]
    rows += [NewsEntry(p.completed_turn, p.system_id, None, "FORGOTTEN HYPERLANE",
                      f"{game.system_name(p.system_id)} ↔ {game.system_name(p.destination)}",
                      f"{game.empire_name_for(p.owner)} recovered a private, permanent passage. Travel takes one turn in either direction.")
             for p in hyperlanes.visible_routes(game)]
    rows += [NewsEntry(e.turn, e.system_id, None, "NEUTRAL ENCOUNTER", game.system_name(e.system_id),
                      e.message, e.id) for e in encounters.news(game)]
    for index, discovery in enumerate(game.exploration.discoveries):
        # Observer discoveries already have an empire-activity dispatch.
        if discovery.owner != "player":
            continue
        spec = exploration.DISCOVERIES[discovery.kind]
        detail = f"{spec.reward} · {spec.description}"
        rows.append(NewsEntry(discovery.turn, discovery.system_id, None, "DISCOVERY",
                              spec.name, detail, index+1))
    if game.hotseat:
        seat = game.hotseat.seats[game.hotseat.identity("player")]
        for index, line in enumerate(seat.history, 1):
            stamp, _, message = line.partition("  ")
            turn = int(stamp[1:]) if stamp[1:].isascii() and stamp[1:].isdigit() else game.turn
            rows.append(NewsEntry(turn, None, None, "TURN REPORT", message or line, "", index))
    return sorted(rows, key=lambda n: (n.turn, n.order, n.system_id if n.system_id is not None else -1,
                                      n.planet_id if n.planet_id is not None else -1), reverse=True)


def unread_count(game, *, interrupting_only=False):
    """Count unread visible reports for the Turn news badge."""
    discoveries = (0 if interrupting_only else
                   sum(d.owner == "player"
                       for d in game.exploration.discoveries[game.exploration.news_read:]))
    private = game.hotseat.seats[game.hotseat.identity("player")].unread if game.hotseat and not interrupting_only else 0
    return (private+tomb_worlds.unread_count(game)+sum(r.id > game.raid_news_read for r in raiding.news(game))+
            sum(r.observer == "player" and r.id > game.sensor_news_read for r in game.sensor_reports)+
            sum(e.id > game.observer_news_read for e in game.observer_events)+
            sum(e.id > game.council.news_read for e in game.council.events)+
            sum(e.id > game.black_holes.news_read for e in black_holes.events(game))+
            sum(i >= game.specialists.news_read and (e.owner == "player" or game.is_observer)
                for i, e in enumerate(game.specialists.events))+
            sum(e.id > game.diplomatic_news_read and (not interrupting_only or not e.quiet)
                for e in game.diplomatic_news)+
            sum(not p.news_read for p in hyperlanes.visible_routes(game))+
            sum(e.id > game.encounters.news_read for e in encounters.news(game))+discoveries)


def mark_read(game):
    if game.hotseat:
        game.hotseat.seats[game.hotseat.identity("player")].unread = 0
    game.exploration.news_read = len(game.exploration.discoveries)
    game.encounters.news_read = game.encounters.next_event_id-1
    game.news_read_turn = game.turn
    game.raid_news_read = game.next_raid_id-1
    game.sensor_news_read = game.next_sensor_report_id-1
    game.observer_news_read = game.next_observer_event_id-1
    game.council.news_read = game.council.next_event_id-1
    game.black_holes.news_read = len(game.black_holes.events)
    game.specialists.news_read = len(game.specialists.events)
    game.diplomatic_news_read = game.diplomatic_news[-1].id if game.diplomatic_news else 0
    for project in hyperlanes.visible_routes(game):
        project.news_read = True
