"""First meetings, archived greetings and live diplomatic audiences."""

from math import sin

import pygame as pg

from . import campaign_navigation, envoy, envoy_art, first_contact
from . import campaign_ui as ui
from . import diplomacy as rules
from . import galaxy_chrome as chart
from .branding import draw_battle_brand
from .negotiation_view import open_panel
from .personalities import PERSONALITIES
from .race_art import draw_race_emblem
from .races import RACES
from .ui import CYAN, GOLD, INK, MUTED, RED, font, paragraph, text, wrapped_lines

NAMES = {
    "trade": "Trade pact",
    "research": "Research pact",
    "non_aggression": "Non-aggression pact",
    "friendship": "Friendship",
}
REVIEW = {
    "trade": "Review trade",
    "research": "Review research",
    "non_aggression": "Review non-aggression",
    "friendship": "Review friendship",
}


def layout(body):
    """Keep the scene above two columns when the window is too tall for a sidebar."""
    if body.h >= body.w * 0.75 and body.h >= 660:
        height = min(round(body.w * 0.66), body.h - 330)
        field = pg.Rect(body.x, body.y, body.w, height)
        side = pg.Rect(body.x, field.bottom, body.w, body.bottom - field.bottom)
        return field, side, True
    width = max(320, round(body.w * 0.30))
    field = pg.Rect(body.x, body.y, body.w - width, body.h)
    return field, pg.Rect(field.right, body.y, width, body.h), False


def caption(s, field, channel, race):
    live = channel.mode == "live"
    line = (channel.line or channel.opening()) if live else PERSONALITIES[race.id].greeting
    x = field.x + round(field.w * 0.05)
    size = max(16, min(34, round(min(field.w * 0.025, field.h * 0.037))))
    width = round(field.w * 0.656)
    lines = wrapped_lines(line, width, size)
    # A balanced break for a short two-line exchange.
    if len(lines) == 2:
        for i in range(9, 5, -1):
            attempt = wrapped_lines(line, width * i // 10, size)
            if len(attempt) != 2:
                break
            lines = attempt
        sentence = line.partition(". ")
        if (
            sentence[1]
            and font(size).size(sentence[2])[0] <= width
            and font(size).size(sentence[0] + ".")[0] <= width
        ):
            lines = [sentence[0] + ".", sentence[2]]
    if len(lines) > 3:
        width = round(field.w * 0.75)
        while size > 14 and len(wrapped_lines(line, width, size)) > 3:
            size -= 1
        lines = wrapped_lines(line, width, size)
    leading = font(size).get_linesize() + 1
    bottom = field.bottom - round(field.h * 0.058)
    if channel.status:
        # Keep the rules summary distinct from the envoy's spoken response.
        small = min(17, max(14, round(field.h * 0.021)))
        rows = wrapped_lines(channel.status, round(field.w * 0.89), small)
        h = font(small).get_linesize() + 2
        bottom = field.bottom - round(field.h * 0.035) - len(rows) * h
        for i, row in enumerate(rows):
            text(s, row, (x, bottom + i * h), small, chart.GREEN if channel.reaction > 0 else GOLD)
        bottom -= 8
    top = bottom - len(lines) * leading
    title = {
        "terran": "Terran",
        "wanderers": "Wanderer",
        "concord": "Dominion",
        "serevan": "Serevan",
        "skirr": "Skirr",
        "remnant": "Remnant",
    }.get(race.id, race.name)
    text(
        s,
        title.upper() + " ENVOY",
        (x, top - max(23, round(size * 1.15))),
        max(14, round(size * 0.71)),
        GOLD,
        "sans_bold",
        2,
    )
    for i, line in enumerate(lines):
        text(s, line, (x, top + i * leading), size, (247, 250, 255))


def scene(app, body):
    s, channel = app.canvas, app.transmission
    state = app.game.diplomacy_between("player", channel.owner)
    race = RACES[channel.race]
    field, side, stacked = layout(body)
    t = envoy_art.draw(app, field, channel, state)
    caption(s, field, channel, race)
    live = channel.mode == "live"
    if live:
        back = pg.Rect(field.x + 19, field.y + 14, 134, 40)
        b = app.button("audience_contacts", "Contacts", back, lambda: end(app), "chart_region")
        chart.plate(s, back, "tool", app.is_active(b), app.pressed == b.key)
        chart.icon(s, "out", (back.x + 23, back.centery), 21, CYAN, flipped=True)
        ui.label(s, b.label, back.x + 42, back.centery, 16, INK, "sans_bold")
    is_archive = channel.mode == "archive"
    badge = "REPLAY" if is_archive else "LIVE"
    tint = GOLD if is_archive else (119, 255, 225)
    w = 115 if is_archive else 87
    r = pg.Rect(field.right - w - 17, field.y + 16, w, 34)
    bg = pg.Surface(s.rect(r).size, pg.SRCALPHA)
    pg.draw.rect(bg, (4, 15, 27, 166), bg.get_rect(), border_radius=round(8 * s.scale))
    pg.Surface.blit(s, bg, s.point(r.topleft))
    pg.draw.circle(s, tint, (r.x + 17, r.centery), round(4 + sin(t * 3) * 0.65))
    text(s, badge, (r.x + 31, r.centery - 10), 15, tint, "sans_bold", 2)
    chart.gradient(s, side, chart.PANEL)
    if stacked:
        s.fill(CYAN, (side.x, side.y, side.w, 2))
        left = pg.Rect(side.x, side.y, side.w // 2, side.h)
        right = pg.Rect(left.right, side.y, side.w - left.w, side.h)
        s.fill(chart.RULE, (left.right, side.y + 24, 1, side.h - 48))
    else:
        s.fill(CYAN, (side.x, side.y, 2, side.h))
        edge = side.y + round(side.h * (0.457 if live else 0.425))
        left = pg.Rect(side.x, side.y, side.w, edge - side.y)
        right = pg.Rect(side.x, edge, side.w, side.bottom - edge)
    gap = min(36, max(18, round(left.w * 0.069)))
    left.inflate_ip(-gap * 2, 0)
    right.inflate_ip(-gap * 2, 0)
    identity(app, left, race, state, live)
    return right, state


def seal(s, race, x, y, radius):
    if race.id != "kharuun":
        draw_race_emblem(s, race.id, (x, y), radius)
        return

    def point(a, b):
        return round(x + a * radius), round(y + b * radius)

    for n in (1, -1):
        pg.draw.aalines(s, GOLD, True, [point(0, -1), point(0.72 * n, 0), point(0, 1), point(0.22 * n, 0)])
        pg.draw.line(s, GOLD, point(0.22 * n, 0), point(0.72 * n, 0))


def identity(app, r, race, state, live):
    s = app.canvas
    x, w = r.x, r.w

    def y(f):
        return r.y + round(r.h * f)

    name = app.game.empire_name_for(app.transmission.owner)
    radius = min(28, max(13, round(r.h * 0.077)))
    seal(s, race, x + radius, y(0.108), radius)
    text(
        s,
        "DIPLOMACY",
        (x + radius * 2 + 14, y(0.108) - 10),
        max(14, min(17, r.h // 21)),
        GOLD,
        "sans_bold",
        3,
    )
    size = min(42, max(23, round(w * 0.093)), max(22, r.h // 8))
    while size > 21 and font(size, "title").size(name)[0] > w:
        size -= 1
    ui.label(s, name, x, y(0.287), size, INK, "title", width=w)
    medium = min(21, max(15, w // 21))
    ui.label(s, race.focus, x, y(0.419), medium, GOLD, width=w)
    ui.rule(s, x, y(0.525), w)
    color = RED if state.at_war or state.relations < 0 else chart.GREEN if state.relations >= 25 else GOLD
    value = f"{state.relations:+}"
    label = "At war" if state.at_war else state.attitude
    ui.label(s, "Relations", x, y(0.624), medium, chart.MIST, "sans_bold")
    ui.label(
        s,
        label,
        r.right - font(medium, "sans_bold").size(value)[0] - 13,
        y(0.624),
        medium,
        INK,
        "sans_bold",
        right=True,
    )
    ui.label(s, value, r.right, y(0.624), medium, color, "sans_bold", right=True)
    mid = r.centerx
    pos = round(state.relations * w / 200)
    ui.meter(s, x, y(0.724), w, 0, h=6)
    s.fill(color, (mid + min(pos, 0), y(0.724), abs(pos), 6))
    s.fill(INK, (mid - 1, y(0.724) - 6, 2, 18))
    if live:
        active = [k for k in rules.TREATIES if getattr(state, k + "_active")]
        title = "Agreements"
        value = f"{len(active)} active" if active else "None"
        if len(active) == 1:
            title = "Trade agreement" if active[0] == "trade" else NAMES[active[0]]
            value = "Active"
        if state.at_war:
            title = "Hostilities"
            value = "At war"
        ui.rule(s, x, y(0.828), w)
        chart.icon(s, "diplomacy", (x + 18, y(0.924)), min(32, medium + 9), CYAN)
        ui.label(s, title, x + 42, y(0.924), medium - 1, INK, width=w - 137)
        color = RED if state.at_war else chart.GREEN if active else chart.MIST
        ui.label(s, value, r.right, y(0.924), medium - 1, color, "sans_bold", right=True)
        if active:
            pg.draw.circle(
                s, color, (r.right - font(medium - 1, "sans_bold").size(value)[0] - 15, y(0.924)), 4
            )
        ui.rule(s, x, r.bottom, w)
    else:
        ui.label(s, race.name, x, y(0.897), medium, race.color, "sans_bold", width=w)


def draw_contact(app):
    mode = "archive" if app.contact_replay else "greeting"
    ch = app.transmission
    if not ch or ch.game is not app.game or ch.owner != app.contact_owner or ch.mode != mode:
        envoy.connect(app, app.contact_owner, mode)
    with ui.native_bars(app):
        s = app.canvas
        w, h = s.get_size()
        chart.gradient(s, pg.Rect(0, 0, w, 70))
        x = draw_battle_brand(s, pg.Rect(0, 0, w // 2, 70))
        ui.label(
            s, "Transmission archive" if app.contact_replay else "First contact", x, 22, 22, INK, "sans_bold"
        )
        r, state = scene(app, pg.Rect(0, 70, w, h - 162))
        ui.label(s, f"TURN {state.contact_turn:03}", w - 29, 36, 16, MUTED, "mono", right=True)
        nature = PERSONALITIES[app.transmission.race]
        size = min(21, max(15, r.w // 21))
        ui.section(s, "Disposition", r.x, r.y + 23, r.w)
        end_y = paragraph(s, nature.traits, (r.x, r.y + 45), r.w, size, GOLD, size + 6)
        paragraph(s, nature.summary, (r.x, end_y + 12), r.w, size, INK, size + 8)
        chart.gradient(s, pg.Rect(0, h - 92, w, 92))
        margin = 24 if w < 1100 else 64
        limit = campaign_navigation.rects((w, h))[0].left - 12
        remaining = len(first_contact.pending(app.game))
        short = w < 1090
        skip = not app.contact_replay and remaining > 1
        bw = min(292, (limit - margin - 12) // 2 if skip else limit - margin)
        if skip:
            app.button(
                "contact_skip",
                f"Skip all ({remaining})" if short else f"Skip remaining ({remaining})",
                (limit - 2 * bw - 12, h - 80, bw, 54),
                app.skip_contacts,
                "chart_action",
            )
        label = "Back to diplomacy" if app.contact_replay else "Continue" if bw < 210 else "Acknowledge"
        app.button(
            "contact_continue", label, (limit - bw, h - 80, bw, 54), app.finish_contact, "chart_primary"
        )


def end(app):
    app.transmission.selection = ""
    envoy.back(app)


def select(app, key):
    app.transmission.selection = key
    app.focus = "audience_back"
    app.buttons = []
    app.pressed = None


def symbol(s, key, center, size, color):
    x, y = center
    if key in chart.ICONS:
        chart.icon(s, key, center, size, color)
        return

    def stroke(points):
        pg.draw.lines(
            s, color, False, [(x + round(a * size / 24), y + round(b * size / 24)) for a, b in points], 2
        )

    if key == "research":
        stroke([(-5, -10), (5, -10)])
        stroke([(-3, -10), (-3, -4), (-10, 8), (-9, 10), (9, 10), (10, 8), (3, -4), (3, -10)])
        stroke([(-6, 3), (6, 3)])
    elif key == "non_aggression":
        stroke([(0, 11), (-7, 6), (-9, 1), (-9, -7), (0, -10), (9, -7), (9, 1), (7, 6), (0, 11)])
        stroke([(0, -5), (0, 5)])
    elif key == "trade":
        for sign in (-1, 1):
            stroke([(-10 * sign, -5 * sign), (10 * sign, -5 * sign), (6 * sign, -9 * sign)])
            stroke([(10 * sign, -5 * sign), (6 * sign, -1 * sign)])
    else:
        chart.icon(s, "diplomacy", center, size, color)


def choice(app, key, title, r, callback):
    s = app.canvas
    b = app.button("audience_" + key, title, r, callback, "chart_region")
    active = app.is_active(b)
    chart.plate(s, r, "action", active, app.pressed == b.key)
    size = min(20, max(15, r.w // 22))
    symbol(s, key, (r.x + round(0.088 * r.w), r.centery), min(r.h - 10, size + 8), CYAN)
    ui.label(s, title, r.x + round(0.185 * r.w), r.centery, size, INK, "sans_bold", width=round(0.718 * r.w))
    chart.icon(s, "out", (r.right - round(0.057 * r.w), r.centery), size + 4, CYAN)


def detail(app, r, state):
    s = app.canvas
    channel = app.transmission
    key = channel.selection
    owner = channel.owner
    game = app.game
    active = getattr(state, key + "_active")
    command = ("end_" if active else "") + key
    reason = game.diplomacy_error(command, owner)
    if key == "trade":
        bonus = rules.trade_income(game, "player", owner)
        effect = f"Gain {bonus} CR and 1 point of trust per turn."
    elif key == "research":
        bonus = (
            rules.RESEARCH_INCOME
            + RACES[game.race_id].research_bonus
            + game.bonuses_for().get("pact_research", 0)
        )
        effect = f"Gain {bonus} RP and 1 point of trust per turn."
    elif key == "non_aggression":
        effect = "Blocks attacks, raids and bombardment. Gain 1 trust per turn."
    else:
        effect = "Share scanners, trade and non-aggression. Gain 2 trust per turn."
    if active:
        note = f"Ending costs {PERSONALITIES[channel.race].breach} relations."
    elif game.human_controls(owner):
        note = "The other player decides on their turn."
    else:
        threshold = rules.acceptance_threshold(game, key, owner)
        note = f"Will accept at {threshold:+} relations. You have {state.relations:+}."
    small = r.h < 310
    size = 15 if small else min(20, max(16, r.w // 22))
    y = r.y + round(r.h * 0.09)
    ui.section(s, NAMES[key] if r.w < 305 else rules.TREATIES[key], r.x, y, r.w)
    after = paragraph(s, effect, (r.x, y + (20 if small else 32)), r.w, size, INK, size + 5)
    paragraph(
        s,
        reason or note,
        (r.x, after + (5 if small else 13)),
        r.w,
        size,
        GOLD if reason else chart.MIST,
        size + 5,
    )
    h = min(50, max(33, round(r.h * 0.128)))
    y = r.bottom - h * 2 - (21 if small else 42)
    action = "End agreement" if active else "Send proposal"
    app.button(
        "audience_submit",
        action,
        (r.x, y, r.w, h),
        lambda: app.diplomatic_action(command),
        "chart_tool" if reason else "chart_primary",
        enabled=reason is None,
    )
    half = (r.w - 10) // 2
    ui.button(app, "audience_back", "Back", (r.x, y + h + 9, half, h), lambda: envoy.back(app))
    ui.button(
        app,
        "audience_why",
        "Why?",
        (r.right - half, y + h + 9, half, h),
        lambda: open_panel(app, owner, reasons=True, action=key),
    )


def draw_audience(app):
    body = app.campaign_page.main if app.campaign_page else app.canvas.get_rect()
    r, state = scene(app, body)
    ch = app.transmission
    if ch.selection:
        detail(app, r, state)
        return
    ui.section(app.canvas, "Proposals" if not state.at_war else "At war", r.x, r.y + round(r.h * 0.084), r.w)
    if state.at_war:
        actions = [
            ("diplomacy", "Negotiate peace", lambda: open_panel(app, ch.owner)),
            ("info", "Values & history", lambda: app.show_alignment(ch.owner)),
            ("flag", "Rival report", app.open_rival),
        ]
    else:
        actions = []
        for key in sorted(NAMES, key=lambda k: getattr(state, k + "_active")):
            name = (REVIEW if getattr(state, key + "_active") else NAMES)[key]
            actions.append((key, name, lambda k=key: select(app, k)))
    step = round(r.h * 0.157)
    bh = min(76, step - max(5, round(0.022 * r.h)))
    for i, (key, title, callback) in enumerate(actions):
        choice(app, key, title, pg.Rect(r.x, r.y + round(r.h * 0.156) + i * step, r.w, bh), callback)
    close = pg.Rect(r.x, r.bottom - round(r.h * 0.174), r.w, min(58, round(r.h * 0.122)))
    if not state.at_war:
        more = close.copy()
        more.w = round(r.w * 0.30)
        close.left = more.right + 10
        close.width = r.right - close.x
        app.button("audience_more", "More…", more, lambda: open_panel(app, ch.owner), "chart_tool")
    app.button("audience_end", "End transmission", close, lambda: end(app), "chart_tool")
