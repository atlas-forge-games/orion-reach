"""Treaties, shared intelligence and a selectable portrait overview of relations."""

import pygame as pg

from . import alignment, diplomacy as rules, envoy, first_contact, diplomatic_preferences
from .race_art import draw_race_portrait
from .races import RACES
from .personalities import personality
from .ui import CYAN, FAINT, GOLD, INK, LINE, MUTED, RED, panel, paragraph, shorten, text


def relation_color(score):
    return CYAN if score >= 25 else RED if score < 0 else GOLD


def select_contact(app, owner):
    app.rival_id, app.rival_page = owner, 0


def draw_relations_strip(app):
    game, surface = app.game, app.canvas
    owners, selected = first_contact.known_opponents(game), app.selected_rival_id()
    panel(surface, (64, 186, 1312, 126))
    text(surface, "RELATIONS TO YOU", (80, 198), 9, MUTED, "mono", 1)
    draw_race_portrait(surface, game.race_id, (80, 220, 40, 40))
    text(surface, shorten(game.empire_name, 105, 11), (129, 224), 11, INK)
    text(surface, f"{len(owners)} contacts", (129, 244), 10, FAINT)
    app.button("contact_previous", "←", (80, 274, 46, 27), lambda: app.change_rival(-1), enabled=len(owners)>1)
    app.button("contact_next", "→", (137, 274, 46, 27), lambda: app.change_rival(1), enabled=len(owners)>1)
    if not owners:
        text(surface, "Explore to meet other civilizations. Their portraits and relations will appear here.", (266, 240), 15, MUTED)
        return
    # Eleven portraits fit at once; the arrows page through larger galaxies.
    start = (owners.index(selected)//11)*11
    for index, owner in enumerate(owners[start:start+11]):
        x = 246+index*102
        state, race = game.diplomacy_between("player", owner), RACES[game._empire(owner).race_id]
        panel(surface, (x, 193, 96, 111), border=GOLD if selected == owner else LINE)
        draw_race_portrait(surface, race.id, (x+21, 198, 54, 54))
        text(surface, shorten(race.name, 86, 10), (x+5, 258), 10, race.color)
        text(surface, f"{state.relations:+}", (x+25, 278), 17, relation_color(state.relations), "mono")
        app.button(f"diplomacy_contact_{owner}", "", (x, 193, 96, 111),
                   lambda target=owner: select_contact(app, target), "hotspot")


def draw_contact_profile(surface, race, empire_name):
    panel(surface, (64, 330, 338, 450))
    draw_race_portrait(surface, race.id, (145, 347, 176, 176))
    text(surface, shorten(empire_name, 291, 23, "title"), (87, 537), 23, INK, "title")
    text(surface, race.focus, (89, 575), 12, race.color)
    paragraph(surface, diplomatic_preferences.PROFILES[race.id].summary, (89, 603), 290, 13, MUTED, 18)


def draw_treaty(app, owner, state, action, x, y):
    game, surface = app.game, app.canvas
    active = getattr(state, f"{action}_active")
    threshold = rules.acceptance_threshold(game, action, owner)
    included = state.friendship_active and action in ("trade", "non_aggression")
    panel(surface, (x, y, 464, 132))
    text(surface, rules.TREATIES[action], (x+18, y+11), 19, INK)
    text(surface, "INCLUDED" if included else "ACTIVE" if active else "OFFER", (x+445, y+17), 9,
         CYAN if active else FAINT, "mono", right=True)
    if action == "trade":
        effect = f"Your empire: +{rules.trade_income(game, 'player', owner)} CR/turn · +1 relations/turn"
        detail = "Both economies, reduced by distance between capitals."
    elif action == "research":
        gain = rules.RESEARCH_INCOME+RACES[game.race_id].research_bonus+game.bonuses_for().get("pact_research", 0)
        effect = f"Your empire: +{gain} RP/turn · +1 relations/turn"
        detail = "Both empires gain research while the agreement holds."
    elif action == "non_aggression":
        effect = "Blocks attacks, raids and bombardment."
        detail = "+1 relations/turn. Declare war before attacking."
    else:
        effect = "Trade + non-aggression + shared scanners."
        detail = "Live fleet contacts; the included pacts give +2 relations/turn."
        if "race" in game.victory_conditions and "serevan" in (game.race_id, game._empire(owner).race_id):
            detail = "Union forums welcome willing settlers: 1 B / 3 turns, 25 CR."
    text(surface, effect, (x+18, y+41), 13, CYAN if active else GOLD)
    text(surface, detail, (x+18, y+65), 11, MUTED)
    command = f"end_{action}" if active else action
    reason = game.diplomacy_error(command, owner)
    caption = ("Part of your friendship declaration" if included else
               f"Active · End: -{personality(game, owner).breach} relations" if active else
               "The other player decides" if game.human_controls(owner) else
               f"Accepted at {threshold:+} · Current {state.relations:+}")
    text(surface, shorten(caption, 220, 11), (x+18, y+88), 11, MUTED)
    from .negotiation_view import open_panel
    app.button('diplomacy_why_'+action, 'Why?', (x+241, y+86, 65, 31),
               lambda: open_panel(app, owner, reasons=True, action=action), 'ghost')
    hint = reason or ("" if active or game.human_controls(owner) else "Will accept" if state.relations >= threshold else "Will decline")
    text(surface, shorten(hint, 278, 10), (x+18, y+111), 10, FAINT)
    app.button(f"diplomacy_{command}", "Included" if included else "End pact" if active else "Propose",
               (x+315, y+90, 132, 29), lambda a=command: app.diplomatic_action(a), enabled=reason is None)


def draw_diplomacy(app):
    if envoy.live(app):
        from .contact_view import draw_audience
        return draw_audience(app)
    if app.campaign_page and app.campaign_page.side:
        return draw_contacts(app)
    surface, game = app.canvas, app.game
    owner = app.selected_rival_id()
    selected = game.opponents.get(owner)
    app.chrome("DIPLOMATIC CHANNEL")
    app.button("diplomacy_back", "← Back · D", (64, 124, 205, 46), app.close_diplomacy, "ghost")
    app.button("diplomacy_intelligence", "Rival report", (472, 124, 184, 46), app.open_rival)
    app.button("diplomacy_statistics", "Statistics", (672, 124, 130, 46), app.open_statistics)
    app.button("diplomacy_alignment_matrix", "Race alignment matrix", (818, 124, 270, 46), app.show_alignment)
    app.button('diplomacy_affairs', 'Diplomatic affairs', (1104, 124, 272, 46), app.show_diplomatic_affairs,
               enabled=selected is not None)
    draw_relations_strip(app)
    if selected is None:
        draw_contact_profile(surface, RACES[game.race_id], game.empire_name)
        panel(surface, (427, 330, 949, 450))
        text(surface, "No foreign contact yet.", (456, 370), 30, INK, "title")
        paragraph(surface, ("Explore with your ships or detect a foreign fleet to establish a communications channel. "
                  "Civilizations will introduce themselves when contact is confirmed." if game.opponents else
                  "This campaign has no rival empire. Add one from Rival report to open a diplomatic channel."),
                  (458, 430), 836, 18, MUTED, 31)
        app.button("diplomacy_add_rival", "Open Rival report", (457, 620, 318, 51), app.open_rival, "primary")
    else:
        state, race = game.diplomacy_between("player", owner), RACES[selected.race_id]
        draw_contact_profile(surface, race, selected.name)
        app.button("diplomacy_greeting", "Greeting", (87, 649, 115, 36), app.replay_greeting, "ghost")
        app.button("diplomacy_audience", "Open channel", (213, 649, 166, 36),
                   lambda: envoy.connect(app, owner), "chart_action", icon="diplomacy")
        reason = game.diplomacy_error("declare_war", owner)
        app.button("diplomacy_declare_war", "At war" if state.at_war else "Declare war", (87, 699, 292, 39),
                   lambda: app.diplomatic_action("declare_war"), enabled=reason is None)
        from .negotiation_view import open_panel as open_negotiations
        app.button('diplomacy_negotiate', 'Negotiate peace' if state.at_war else 'Proposals & promises',
                   (87, 745, 292, 29), lambda: open_negotiations(app, owner), 'ghost')
        panel(surface, (427, 330, 949, 78))
        color = relation_color(state.relations)
        app.button("diplomacy_alignment", "Values & history", (1144, 337, 208, 24), lambda: app.show_alignment(owner), "ghost")
        breakdown = alignment.relationship(game, "player", owner)
        text(surface, "RELATIONS", (449, 341), 9, MUTED, "mono", 1)
        text(surface, f"{'At war' if state.at_war else state.attitude}  {state.relations:+}", (449, 358), 22, color)
        text(surface, f"Values {breakdown.alignment:+} · History {breakdown.history:+}", (449, 388), 11, MUTED)
        pg.draw.line(surface, LINE, (754, 373), (1348, 373), 5)
        pg.draw.line(surface, MUTED, (1051, 368), (1051, 378), 1)
        pg.draw.circle(surface, color, (round(754+(state.relations+100)/200*594), 373), 6)
        text(surface, "HOSTILE  -100", (754, 390), 9, FAINT, "mono")
        text(surface, "WARM  +100", (1348, 390), 9, FAINT, "mono", right=True)
        for action, x, y in (("trade", 427, 424), ("research", 912, 424),
                             ("non_aggression", 427, 569), ("friendship", 912, 569)):
            draw_treaty(app, owner, state, action, x, y)
        panel(surface, (427, 714, 949, 66))
        text(surface, "RECENT EXCHANGES", (445, 723), 9, GOLD, "mono", 1)
        for index, event in enumerate(reversed(state.events[-2:])):
            y = 740+index*19
            text(surface, f"T{event.turn:03}", (445, y), 10, FAINT, "mono")
            text(surface, shorten(event.message, 849, 11), (506, y), 11, INK)
    from .negotiations import incoming
    offers = incoming(game)
    pending = len(game.tribute_demands)
    caption = (f'{len(offers)} diplomatic proposal(s) awaiting a response.' if offers else
               f'{pending} tribute demand(s) await a response in Diplomatic affairs.' if pending else
               f"Offers: {rules.OFFER_COOLDOWN}-turn cooldown. Kept pacts build trust. Open Diplomatic affairs for negotiations.")
    text(surface, caption, (65, 798), 13, GOLD if pending or offers else MUTED)
    if offers:
        app.button('diplomacy_review_proposal', 'Review proposal', (1104, 791, 272, 30),
                   lambda: app.show_diplomatic_affairs('negotiations', offers[0].sender), 'primary')
    if not app.campaign_page:
        app.button("diplomacy_pause", "Menu", (64, 834, 126, 45), app.pause)
    app.button("diplomacy_save", "Save · F5", (204, 834, 172, 45), app.save_game)
    from .accession_view import open_panel
    app.button("diplomacy_accession", "Populations & accession", (400, 834, 315, 45), lambda: open_panel(app))


def draw_contacts(app):
    """Compare only confirmed contacts. The same treaty checks govern every action."""
    from . import campaign_ui as ui, galaxy_chrome as chart
    from .accession_view import open_panel
    from .negotiations import incoming
    from .galaxy_layout import split_row
    from .race_art import _scaled_portrait

    s, game = app.canvas, app.game
    body, side = ui.heading(app, "Diplomacy", back=("diplomacy_back", "Back", app.close_diplomacy))
    x, w, top = ui.GUTTER, body.w - 2 * ui.GUTTER, body.y
    contacts = first_contact.known_opponents(game)
    owner = app.selected_rival_id()
    index = contacts.index(owner) if owner else 0
    start = index // 5 * 5
    actions = [
        ("intelligence", "Rival report", "info", app.open_rival),
        ("statistics", "Statistics", "empire", app.open_statistics),
        ("alignment_matrix", "Alignment", "flag", app.show_alignment),
    ]
    for i, (key, title, symbol, action) in enumerate(actions):
        ui.tab(
            app, "diplomacy_" + key, title, (x + w - 515 + 172 * i, top + 69, 168, 45), symbol, action, False
        )
    for i, (key, caption, delta) in enumerate([("previous", "←", -1), ("next", "→", 1)]):
        ui.button(
            app,
            "contact_" + key,
            caption,
            (x + w - 105 + i * 55, top + 13, 49, 36),
            lambda d=delta: app.change_rival(d),
            enabled=len(contacts) > 1,
        )
    ui.label(
        s,
        f"{index + 1 if contacts else 0} / {len(contacts)} contacts",
        x + w - 120,
        top + 31,
        15,
        chart.MIST,
        right=True,
    )
    if contacts:
        cols = [x + round(w * factor) for factor in (0.012, 0.34, 0.55, 0.69, 0.84)]
        for col, name in zip(cols, ["Empire", "Relations", "Trade", "Research", "Non-aggression"]):
            ui.cap(s, name, col, top + 151, GOLD if col == cols[0] else chart.MIST)
        ui.rule(s, x, top + 176, w)
        for i, k in enumerate(contacts[start : start + 5]):
            r = pg.Rect(x, top + 177 + i * 73, w, 73)
            rival = game.opponents[k]
            race = RACES[rival.race_id]
            state = game.diplomacy_between("player", k)
            b = app.button(
                "diplomacy_contact_" + k,
                rival.name,
                r,
                lambda key=k: select_contact(app, key),
                "chart_region",
            )
            ui.row(s, r, k == owner, app.is_active(b))
            draw_race_portrait(s, race.id, pg.Rect(cols[0] + 3, r.y + 8, 56, 56))
            for line, dy, fg, sz in (
                (rival.name, 22, CYAN if k == owner else INK, 18),
                (race.focus, 52, race.color, 14),
            ):
                ui.label(
                    s,
                    line,
                    cols[0] + 74,
                    r.y + dy,
                    sz,
                    fg,
                    "sans_bold" if sz == 18 else "sans",
                    width=cols[1] - cols[0] - 82,
                )
            score = state.relations
            c = chart.GREEN if score >= 25 else RED if score < 0 else GOLD
            left, ww = cols[1], cols[2] - cols[1] - 29
            ui.label(s, "At war" if state.at_war else state.attitude, left, r.y + 23, 16, INK, "sans_bold")
            ui.label(s, f"{score:+}", left + ww, r.y + 23, 16, c, "sans_bold", right=True)
            ui.meter(s, left, r.y + 49, ww, 0)
            center = left + ww // 2
            span = round(ww * score / 200)
            s.fill(c, (min(center, center + span), r.y + 49, abs(span), 5))
            s.fill(chart.MIST, (center - 1, r.y + 45, 2, 13))
            for col, active in zip(
                cols[2:], (state.trade_active, state.research_active, state.non_aggression_active)
            ):
                ui.label(
                    s,
                    "Active" if active else "—",
                    col + 5,
                    r.centery,
                    15,
                    chart.GREEN if active else chart.MIST,
                    "sans_bold",
                )
        selected = game.opponents[owner]
        race = RACES[selected.race_id]
        state = game.diplomacy_between("player", owner)
        for action, r in zip(
            ("trade", "research", "non_aggression", "friendship"), split_row(x, top + 559, w, 104, 4, 10)
        ):
            pact(app, owner, state, action, r)
    else:
        race = RACES[game.race_id]
        ui.label(s, "No foreign contact yet", x, top + 245, 31, INK, "title")
        paragraph(
            s,
            "Explore with your ships to establish a communications channel."
            if game.opponents
            else "Add a civilization in the rival report.",
            (x, top + 289),
            w - 32,
            18,
            MUTED,
        )
        ui.button(
            app, "diplomacy_add_rival", "Open Rival report", (x, top + 363, 294, 46), app.open_rival, "info"
        )
    offers = incoming(game)
    y = body.bottom - 62
    ui.button(
        app,
        "diplomacy_accession",
        "Populations & accession",
        (x, y, 264, 42),
        lambda: open_panel(app),
        "people",
    )
    if offers:
        ui.button(
            app,
            "diplomacy_review_proposal",
            f"Review proposals · {len(offers)}",
            (x + 276, y, 218, 42),
            lambda: app.show_diplomatic_affairs("negotiations", offers[0].sender),
            "news",
        )
    pending = len(game.tribute_demands)
    ui.button(
        app,
        "diplomacy_affairs",
        "Diplomatic affairs" + (f" · {pending}" if pending else ""),
        (x + w - 242, y, 242, 42),
        app.show_diplomatic_affairs,
        "diplomacy",
        enabled=owner is not None,
    )
    if owner and state.events:
        event = state.events[-1]
        ui.label(s, f"Turn {event.turn}   {event.message}", x, top + 684, 14, MUTED, width=w)
    # Portrait and priorities stay in place as the selection changes.
    x, w = side.x + 23, side.w - 46
    height = min(308, side.w - 1, side.h - 454) if owner else min(344, side.w - 1)
    region = s.rect((side.x + 1, top, side.w - 1, height))
    source = _scaled_portrait(race.id, (region.w, region.w))
    if source:
        pg.Surface.blit(s, source, region, (0, 0, *region.size))
    else:
        draw_race_portrait(s, race.id, pg.Rect(side.centerx - 100, top + 45, 200, 200))
    y = top + height
    ui.cap(s, "Foreign contact" if owner else "Our civilization", x, y + 27, GOLD)
    ui.label(s, selected.name if owner else game.empire_name, x, y + 69, 25, INK, "title", width=w)
    ui.label(s, race.focus, x, y + 105, 16, race.color, "sans_bold", width=w)
    ui.section(s, "Priorities", x, y + 149, w)
    paragraph(s, diplomatic_preferences.PROFILES[race.id].summary, (x, y + 171), w, 16, MUTED, 21)
    if owner:
        y = side.bottom - 156
        ui.button(app, "diplomacy_audience", "Open channel", (x, y - 53, w, 44),
                  lambda: envoy.connect(app, owner), "diplomacy")
        ui.button(app, "diplomacy_greeting", "Greeting", (x, y, w // 2 - 5, 36), app.replay_greeting)
        ui.button(
            app,
            "diplomacy_declare_war",
            "At war" if state.at_war else "Declare war",
            (x + w // 2 + 5, y, w // 2 - 5, 36),
            lambda: app.diplomatic_action("declare_war"),
            enabled=game.diplomacy_error("declare_war", owner) is None,
        )
        ui.button(
            app,
            "diplomacy_alignment",
            "Values & history",
            (x, y + 45, w, 39),
            lambda: app.show_alignment(owner),
            "info",
        )
        from .negotiation_view import open_panel as negotiate

        ui.button(
            app,
            "diplomacy_negotiate",
            "Negotiate peace" if state.at_war else "Proposals & promises",
            (x, y + 94, w, 43),
            lambda: negotiate(app, owner),
            "diplomacy",
        )


def pact(app, owner, state, action, r):
    from . import campaign_ui as ui, galaxy_chrome as chart
    from .negotiation_view import open_panel

    s, game = app.canvas, app.game
    chart.gradient(s, r)
    active = getattr(state, action + "_active")
    included = state.friendship_active and action in ("trade", "non_aggression")
    command = "end_" + action if active else action
    reason = game.diplomacy_error(command, owner)
    title = rules.TREATIES[action]
    ui.label(s, title, r.x + 10, r.y + 18, 15, chart.GREEN if active else INK, "sans_bold", width=r.w - 19)
    hint = (
        "Included in friendship"
        if included
        else f"Ending costs {personality(game, owner).breach} relations"
        if active
        else "Player decision"
        if game.human_controls(owner)
        else f"Accepted at {rules.acceptance_threshold(game, action, owner):+}"
    )
    ui.label(s, reason or hint, r.x + 10, r.y + 46, 14, chart.MIST, width=r.w - 16)
    ui.button(
        app,
        "diplomacy_why_" + action,
        "Why?",
        (r.x + 9, r.y + 66, 62, 31),
        lambda: open_panel(app, owner, reasons=True, action=action),
    )
    ui.button(
        app,
        "diplomacy_" + command,
        "Included" if included else "End pact" if active else "Propose",
        (r.x + 78, r.y + 66, r.w - 86, 31),
        lambda: app.diplomatic_action(command),
        enabled=reason is None,
    )
