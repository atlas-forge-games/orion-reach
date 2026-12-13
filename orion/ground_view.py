"""Landing orders and read-only replays of planetary and habitat battles."""

from dataclasses import dataclass
from math import ceil

import pygame as pg

from . import (
    boarding,
    branding,
    campaign_navigation,
    campaign_ui,
    ground_replay,
    ground_scene,
    motherships,
    raiding,
)
from . import galaxy_chrome as chart
from . import production as production_balance
from .campaign_ui import label
from .combat_light import pixel_region
from .ground_combat import forces, resolve
from .model import RuleError
from .race_art import draw_race_portrait
from .ui import CYAN, GOLD, INK, font
from .victory import InvasionReport, transport_losses, troop_transports


@dataclass(frozen=True)
class Theatre:
    report: InvasionReport
    name: str
    biome: str
    population: int
    blocked: str | None = None

    @property
    def raid(self):
        return self.report.cause in ("raid", "mothership_raid")

    @property
    def mobile(self):
        return self.report.cause in ("boarding", "mothership_raid")

    @property
    def tomb(self):
        return self.report.cause == "tomb"

    @property
    def title(self):
        if self.tomb:
            return f"Awakening on {self.name}"
        if self.raid:
            return f"Raid on {self.name}"
        return ("Boarding of " if self.mobile else "Invasion of ") + self.name

    @property
    def warning(self):
        if self.mobile:
            return "Boarding starts a war and sets relations to −100."
        return "Treaties will end and relations will fall to −100."

    def rules(self):
        rules = (
            "Both sides act at the same time. Every four troops inflict one casualty per round, rounded up. "
            "Fortifications raise defensive firepower. Lost troops cost transports, rounded up to full loads. "
            "Full surviving squads re-embark. Figures represent groups. The counters show exact troop numbers. "
        )
        if self.mobile:
            rules += "Habitat decks give defenders +25% firepower. "
        if self.raid and self.mobile:
            rules += (
                "A raid leaves the habitat with its owner. Stores take ten turns to replenish. "
                "Varkesh may take up to a quarter of the population, leaving at least one."
            )
        elif self.raid:
            rules += (
                "Remaining troops and captives return home. Inhabited colonies keep their owner. "
                "Empty colonies are abandoned. The homeworld holds up to 100 slave units, each with a 5% mortality risk per turn."
            )
        else:
            rules += (
                "Remaining troops garrison the captured "
                + ("mothership." if self.mobile else "colony.")
                + " The population and facilities survive."
                + ("" if self.mobile else " Capture destroys any Ascension Gate.")
            )
        return rules


def theatre(app):
    """Only a plan calculates a forecast. A report remains valid if a habitat is gone."""
    game = app.game
    if app.ground_reports:
        report = app.ground_reports[0]
        try:
            planet = game.planet_at(report.system_id, report.planet_id)
        except RuleError:
            if report.cause not in ("boarding", "mothership_raid"):
                raise
            return Theatre(report, report.target_name, "Mobile habitat", 0)
        return Theatre(report, report.target_name or planet.name, planet.biome, planet.population)

    sid, pid = app.ground_target
    planet = game.planet_at(sid, pid)
    count = len(troop_transports(game, sid))
    attack = count * production_balance.TROOP_STRENGTH
    credits = resources = captives = 0
    if planet.habitat:
        ship = motherships.ship_for(game, planet)
        defence = boarding.defending_forces(game, ship)
        blocked = boarding.error(game, ship.id, app.ground_mode)
        cause = "mothership_raid" if app.ground_mode == "raid" else "boarding"
        if cause == "mothership_raid":
            credits, resources, captives = boarding.loot(game, ship)
    else:
        defence = forces(planet, game.bonuses_for(planet.owner))
        blocked = game.invasion_error(sid, pid)
        cause = "raid" if raiding.is_varkesh(game) else "invasion"
        if cause == "raid":
            captives, credits = raiding.expected_loot(game, planet)
    outcome = resolve(attack, defence)
    forecast = InvasionReport(
        "player",
        sid,
        pid,
        attack,
        defence.strength,
        count,
        outcome.captured,
        planet.owner,
        defence.militia,
        defence.garrison,
        defence.defence_bonus,
        outcome.attackers,
        outcome.defenders,
        outcome.rounds,
        cause,
        slaves_taken=captives,
        credits_stolen=credits,
        resources_stolen=resources,
    )
    return Theatre(forecast, planet.name, planet.biome, planet.population, blocked)


def faction(app, owner):
    game = app.game
    if owner != "player" and owner not in game.opponents:
        return ground_scene.Side("The Remnant", "remnant", (97, 235, 172))
    race = game.race_id if owner == "player" else game.opponents[owner].race_id
    color = app.empire_color(owner)
    # Stronger saturation than small map markers keeps a silhouette clear in dust.
    tint = {(44, 164, 255): (61, 194, 255), (250, 168, 111): (255, 122, 75)}.get(color, color)
    return ground_scene.Side(game.empire_name_for(owner), race, tint)


def phase_label(site, playback):
    if playback is None:
        return "RAID PLAN" if site.raid else "BOARDING PLAN" if site.mobile else "LANDING PLAN"
    if playback.finished:
        return "BATTLE REPORT"
    if playback.paused:
        return "PAUSED"
    if playback.elapsed < ground_replay.DEPLOY:
        return "AWAKENING" if site.tomb else "DOCKING" if site.mobile else "LANDING"
    if playback.elapsed >= ground_replay.ceasefire(site.report):
        return "AFTERMATH"
    index = int((playback.elapsed - ground_replay.DEPLOY) / ground_replay.interval(site.report))
    return f"ROUND {index + 1:02} / {len(site.report.rounds):02}"


def header(app, site, playback, armies, field, counts):
    s, r = app.canvas, site.report
    w = field.w
    compact = w < 1100
    margin = 18 if compact else 30
    top = 62 if field.top < 150 else 74
    chart.gradient(s, (0, 0, w, top))
    x = branding.draw_battle_brand(s, pg.Rect(0, 0, w // 3, top))
    title_size = 22 if compact else 28
    label(s, site.title, x, top // 2 - 13, title_size, INK, "title", width=round(w * 0.49) - x)
    right = w - (176 if compact else 219)
    info = app.game.systems[r.system_id].name + "   /   " + site.biome
    if site.mobile:
        info = app.game.systems[r.system_id].name + "   /   Mobile habitat"
    if not compact:
        info += f"   /   {site.population} B civilians"
    label(
        s,
        info,
        right - 21,
        top // 2,
        14 if compact else 16,
        chart.MIST,
        width=right - w // 2 - 25,
        right=True,
    )
    s.fill(chart.RULE, (right, 16, 1, top - 32))
    chart.centered(
        s, phase_label(site, playback), (right + w) // 2, top // 2, 16 if compact else 18, GOLD, "mono"
    )
    chart.gradient(s, (0, top, w, field.top - top), chart.PANEL)
    campaign_ui.rule(s, 0, top, w)
    mid = (field.top + top) // 2
    chart.centered(s, "VS", w // 2, mid, 17, chart.MIST, "mono")
    height = field.top - top
    size = height - 22 if not compact else min(54, height - 22)
    initial = ground_replay.survivors(r, 0)
    detail = [
        f"{r.transports} transports  ×  {production_balance.TROOP_STRENGTH} troops"
        if not site.tomb
        else "Awakened Remnant",
        f"{r.garrison} garrison  +  {r.militia} militia   ·   +{r.defence_bonus}% defence",
    ]
    if compact:
        detail[1] = f"{r.garrison} + {r.militia} militia  ·  +{r.defence_bonus}%"
    if playback and playback.finished:
        detail = [f"{n - now} lost of {n} deployed" for n, now in zip(initial, counts)]
    for i, side in enumerate(armies):
        rect = pg.Rect(w - margin - size if i else margin, mid - size // 2, size, size)
        draw_race_portrait(s, side.race, rect)
        pg.draw.rect(s, side.color, rect, 1)
        outer = rect.left - 14 if i else rect.right + 14
        inner = w // 2 + (38 if i else -38)
        width = abs(inner - outer)
        total = counts[i]
        value = f"{total:,}"
        value_size = 24 if compact else 32
        amount = font(value_size, "sans_bold").size(value)[0]
        label(s, value, inner, mid - 6, value_size, side.color, "sans_bold", right=not i)
        if width > 398 and amount < 120:
            label(
                s, "troops", inner + (amount + 9 if i else -amount - 9), mid - 2, 15, chart.MIST, right=not i
            )
            amount += 62
        label(
            s,
            side.name,
            outer,
            mid - 17,
            17 if compact else 21,
            INK,
            "sans_bold",
            width=width - amount - 12,
            right=i,
        )
        label(
            s,
            detail[i],
            outer,
            mid + 4,
            14 if compact else 15,
            chart.MIST,
            width=width - amount - 10,
            right=i,
        )
        y = mid + height // 4 + 3
        start = min(inner, outer)
        s.fill((35, 53, 70), (start, y, width, 6))
        left = round(width * total / max(1, initial[i]))
        s.fill(side.color, (outer - left if i else outer, y, left, 6))
        segments = min(48, initial[i], width // 10)
        for k in range(1, segments):
            s.fill((8, 18, 32), (start + round(width * k / segments), y, 2, 6))
    campaign_ui.rule(s, 0, field.y - 1, w, chart.RULE)


def outcome(site, plan):
    r = site.report
    if site.raid:
        heading = "Raid succeeded" if r.captured else "Raid repelled"
    elif site.mobile:
        heading = "Mothership captured" if r.captured else "Boarding repelled"
    else:
        heading = (
            "Colony captured" if r.captured else ("Awakening repelled" if site.tomb else "Invasion repelled")
        )
    if plan:
        heading = (
            ("Raid success predicted" if site.raid else "Capture predicted")
            if r.captured
            else "Defeat predicted"
        )
    lost, remaining = transport_losses(r.transports, r.attacker_survivors)
    if site.tomb:
        remaining = r.attacker_survivors
    cost = "Unopposed" if not r.rounds else "1 round" if len(r.rounds) == 1 else f"{len(r.rounds)} rounds"
    if not site.tomb:
        cost += f"   ·   Transports lost   {lost} / {r.transports}"
    if plan and site.blocked:
        return "Unavailable", site.blocked, "Landing orders", site.warning
    if site.raid:
        stores = f"   ·   {r.resources_stolen} RES" if site.mobile else ""
        loot = f"{r.credits_stolen} CR{stores}   ·   {r.slaves_taken} captives"
        if plan:
            return heading, cost, "Available on victory", loot
        if not r.captured:
            return heading, cost, "Defenders held", "No stores or captives taken."
        effect = "Colony abandoned" if r.colony_razed else "Ownership unchanged"
        return heading, cost, effect, loot
    if plan:
        return (
            heading,
            cost,
            "Expected survivors",
            f"{r.attacker_survivors} invaders   ·   {r.defender_survivors} defenders",
        )
    if r.captured:
        return (
            heading,
            cost,
            f"New garrison   ·   {remaining}",
            f"Surviving invaders   {r.attacker_survivors}   ·   Re-embarked   {r.attacker_survivors - remaining}"
            if not site.tomb
            else "The Remnant controls the colony.",
        )
    return (
        heading,
        cost,
        f"Defenders remaining   ·   {r.defender_survivors}",
        "Militia recover one troop per turn.",
    )


def commentary(site, t):
    r = site.report
    if t < ground_replay.DEPLOY:
        title = (
            "Vaults opening"
            if site.tomb
            else "Boarding party arriving"
            if site.mobile
            else "Transports descending"
        )
        if t > 1.49:
            title = "Forces deploying"
        return (
            title,
            f"{r.attack} troops advancing",
            "Defensive line",
            f"{r.garrison} garrison   ·   {r.militia} militia",
        )
    n = ground_replay.completed_rounds(r, t)
    if t >= ground_replay.ceasefire(r):
        return outcome(site, False)
    if not n:
        return (
            "First contact",
            "Both sides engage simultaneously.",
            "Defensive line",
            f"+{r.defence_bonus}% defensive firepower",
        )
    row = r.rounds[n - 1]
    return (
        f"Round {n} losses",
        f"{row.attacker_losses} invaders   ·   {row.defender_losses} defenders",
        "Total casualties",
        f"{r.attack - row.attackers} invaders   ·   {r.garrison + r.militia - row.defenders} defenders",
    )


def log_table(app, field, report):
    s = app.canvas
    rows_per_page = max(1, min(7, (field.h - 100) // 26))
    pages = max(1, ceil(len(report.rounds) / rows_per_page))
    app.ground_page = min(app.ground_page, pages - 1)
    first = app.ground_page * rows_per_page
    area = pg.Rect(
        0, 0, min(804, field.w - 64), min(field.h - 12, 94 + 26 * min(len(report.rounds), rows_per_page))
    )
    area.center = field.center
    chart.gradient(s, area, chart.BAR)
    pg.draw.rect(s, chart.RULE, area, 1)
    label(s, "Casualty log", area.x + 24, area.y + 25, 19, GOLD, "sans_bold")
    if pages > 1:
        label(
            s,
            f"{app.ground_page + 1} / {pages}",
            area.right - 146,
            area.y + 25,
            15,
            chart.MIST,
            "mono",
            right=True,
        )
        for key, direction, caption, x in (("ground_previous", -1, "←", 126), ("ground_next", 1, "→", 68)):
            app.button(
                key,
                caption,
                (area.right - x, area.y + 9, 48, 32),
                lambda d=direction: setattr(app, "ground_page", app.ground_page + d),
                "chart_tool",
                enabled=0 <= app.ground_page + direction < pages,
            )
    if not report.rounds:
        label(s, "No defenders remained. The advance was unopposed.", area.x + 24, area.y + 70, 16)
        return
    columns = (0.117, 0.327, 0.509, 0.767, 0.956)
    cells = ("Round", "Invaders lost", "Remaining", "Defenders lost", "Remaining")
    for x, caption in zip(columns, cells):
        label(s, caption, area.x + round(x * area.w), area.y + 59, 15, chart.MIST, "sans_bold", right=True)
    campaign_ui.rule(s, area.x + 22, area.y + 74, area.w - 44)
    for j, row in enumerate(report.rounds[first : first + rows_per_page]):
        for x, value in zip(
            columns, (first + j + 1, row.attacker_losses, row.attackers, row.defender_losses, row.defenders)
        ):
            label(
                s, str(value), area.x + round(x * area.w), area.y + 90 + 26 * j, 16, INK, "mono", right=True
            )


def controls(app, site, playback, area):
    s = app.canvas
    w = area.w
    margin = 24 if w < 1100 else 64
    chart.gradient(s, area, chart.BAR)
    campaign_ui.rule(s, 0, area.top, w)
    if not playback:
        right = campaign_navigation.rects((w, area.bottom))[0].left - 12
        room = right - margin
        back = 80 if room < 500 else 168
        launch = min(266, room - back - 72)
        rules_width = min(124, room - launch - back - 16)
        app.button(
            "ground_cancel",
            "Back" if back < 100 else "←  Back",
            (margin, area.top + 12, back, 54),
            app.close_ground,
            "chart_action",
        )
        app.button(
            "ground_rules",
            "Rules",
            (margin + back + 8, area.top + 12, rules_width, 54),
            lambda: app.show_resource_detail("Rules of engagement", site.rules(), "ground_rules"),
            "chart_tool",
        )
        action = "Launch raid" if site.raid else "Board mothership" if site.mobile else "Launch invasion"
        if launch < 214:
            action = "Raid" if site.raid else "Board" if site.mobile else "Invade"
        app.button(
            "ground_launch",
            action,
            (margin + back + rules_width + 16, area.top + 12, launch, 54),
            app.launch_ground_assault,
            "chart_primary",
            enabled=not site.blocked,
        )
        return

    def toggle_log():
        playback.log_open = not playback.log_open
        app.ground_page = 0

    y = area.centery - 25
    if playback.finished:
        app.button(
            "ground_log",
            "Close log" if playback.log_open else "Casualty log",
            (margin, y, 180, 50),
            toggle_log,
            "chart_active" if playback.log_open else "chart_action",
        )
        if ground_replay.animations_enabled(app):
            app.button(
                "ground_replay",
                "Replay",
                (margin + 192, y, 156, 50),
                lambda: playback.restart(app.time),
                "chart_action",
            )
    else:
        app.button(
            "ground_pause",
            "Resume" if playback.paused else "Pause",
            (margin, y, 140, 50),
            lambda: playback.toggle_pause(app.time),
            "chart_action",
        )
        app.button("ground_skip", "Skip to result", (margin + 152, y, 180, 50), playback.skip, "chart_action")
        if w > 1010:
            label(s, "Space  /  Esc", margin + 350, area.centery, 14, chart.MIST, "mono")
    app.button(
        "ground_continue",
        "Next report" if len(app.ground_reports) > 1 else "Continue",
        (w - margin - 245, y, 245, 50),
        app.close_ground,
        "chart_primary",
    )


def readout(app, site, playback, armies, area):
    s, r = app.canvas, site.report
    chart.gradient(s, area, chart.PANEL)
    campaign_ui.rule(s, 0, area.y, area.w)
    w = area.w
    wide = w >= 1100
    inset = 30 if wide else 20
    if playback:
        bar = ground_replay.duration(r)
        s.fill(CYAN, (0, area.y, round(w * playback.elapsed / bar), 3))
    plan = playback is None
    final = plan or playback.elapsed >= ground_replay.ceasefire(r)
    title, subtitle, right, detail = outcome(site, plan) if final else commentary(site, playback.elapsed)
    tint = armies[0 if r.captured else 1].color if final else INK
    if plan and site.blocked:
        tint = GOLD
    height = area.h - (28 if plan else 0)
    mid = area.y + height // 2
    s.fill(chart.RULE, (w // 2, area.y + 16, 1, height - 32))
    for x, a, b, c in ((inset, title, subtitle, tint), (w // 2 + inset, right, detail, INK)):
        width = w // 2 - 2 * inset
        label(s, a, x, mid - 13, 22 if wide else 18, c, "sans_bold", width=width)
        label(s, b, x, mid + 16, 16 if wide else 14, chart.MIST, width=width)
    if plan:
        warning = site.warning
        if wide and not site.mobile and not site.raid:
            warning += "  Capture destroys any Ascension Gate."
        label(s, warning, inset, area.bottom - 18, 14, GOLD, width=w - 2 * inset)


def draw_ground(app):
    site = theatre(app)
    r = site.report
    armies = faction(app, r.attacker), faction(app, r.defender)
    if app.ground_reports and (not app.ground_replay or app.ground_replay.report is not r):
        ground_replay.enter(app)
    playback = app.ground_replay if app.ground_reports else None
    if playback:
        playback.tick(app)
    t = (
        playback.elapsed + playback.idle
        if playback
        else (app.time if ground_replay.animations_enabled(app) else 0.0)
    )
    completed = ground_replay.completed_rounds(r, t) if playback else 0
    counts = ground_replay.survivors(r, completed)
    with campaign_ui.native_bars(app):
        s = app.canvas
        w, h = s.get_size()
        top = 172 if h >= 790 else 140
        footer = 92
        stats = 134 if h >= 790 else 104
        field = pg.Rect(0, top, w, h - top - footer - stats)
        header(app, site, playback, armies, field, counts)
        seed = f"ground:{app.game.seed}:{r.system_id}:{r.planet_id}"
        ground_scene.draw(pixel_region(s, field), r, armies, site.biome, seed, t, plan=not playback)
        if playback and playback.log_open:
            log_table(app, field, r)
        readout(app, site, playback, armies, pg.Rect(0, field.bottom, w, stats))
        controls(app, site, playback, pg.Rect(0, h - footer, w, footer))
