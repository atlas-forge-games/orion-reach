"""Responsive tactical status, ship readouts and command dock."""

from collections import Counter
from functools import lru_cache

import pygame as pg

from . import (
    branding,
    combat_art,
    combat_camera,
    combat_planets,
    combat_projectiles,
    flagships,
)
from . import combat_geometry as geometry
from . import galaxy_chrome as chart
from .campaign_ui import native_bars
from .combat import (
    BEAMS,
    BOARD_COLUMNS,
    accuracy_breakdown,
    action_error,
    in_range,
    retreat_destination,
)
from .combat_layout import dock_height
from .combat_light import pixel_region
from .empires import PLAYER
from .race_art import draw_race_portrait
from .races import RACES
from .ui import font, shorten, text

BLUE = (98, 214, 255)
AMBER = (248, 198, 115)
WHITE = (234, 244, 253)
MUTED = (151, 183, 205)
RULE = (41, 69, 93)
DIM = (110, 137, 156)
BOLD = "sans_bold"
R = pg.Rect


@lru_cache(maxsize=54)
def symbol(key, sz, c):
    im = pg.Surface((120, 120), pg.SRCALPHA)

    def path(pts, w=7, close=False):
        pg.draw.lines(im, c, close, pts, w)
        if not close:
            for p in (pts[0], pts[-1]):
                pg.draw.circle(im, c, p, w // 2)

    if key == "save":
        path([(14, 15), (87, 15), (106, 34), (106, 106), (14, 106)], 7, True)
        path([(34, 16), (34, 48), (83, 48), (83, 16)])
        path([(35, 105), (35, 70), (86, 70), (86, 105)])
        path([(67, 15), (67, 32)])
    elif key == "auto":
        for off in (0, 46):
            path([(19 + off, 21), (56 + off, 60), (19 + off, 99)], 9)
    elif key == "next":
        path([(20, 20), (76, 60), (20, 100)], 8, True)
        path([(96, 22), (96, 98)], 9)
    elif key == "done":
        pg.draw.circle(im, c, (60, 60), 46, 7)
        path([(36, 63), (55, 80), (85, 44)], 8)
    elif key == "retreat":
        path([(54, 16), (12, 57), (54, 98)], 8)
        path([(14, 57), (83, 57), (102, 71), (102, 102)], 8)
    elif key == "hull":
        path([(60, 8), (107, 33), (107, 87), (60, 112), (13, 87), (13, 33)], 8, True)
        path([(15, 36), (60, 60), (105, 36)])
        path([(60, 60), (60, 107)])
    elif key == "shield":
        path([(60, 9), (103, 26), (101, 58), (90, 83), (60, 108), (30, 83), (19, 58), (17, 26)], 8, True)
        path([(39, 42), (60, 33), (81, 42)], 6)
    elif key == "move":
        path([(9, 72), (108, 13), (66, 110), (50, 78), (9, 72)], 7, True)
        path([(51, 77), (104, 18)])
    elif key == "focus":
        pg.draw.circle(im, c, (60, 60), 39, 6)
        for v in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
            path([(60 + v[0] * i, 60 + v[1] * i) for i in (27, 55)], 8)
        pg.draw.circle(im, c, (60, 60), 7)
    elif key == "log":
        for y in (26, 60, 94):
            path([(44, y), (105, y)], 7)
            pg.draw.circle(im, c, (18, y), 6)
    elif key == "caret":
        path([(20, 81), (60, 38), (100, 81)])
    return pg.transform.smoothscale(im, (sz, sz))


def icon(s, key, pos, size=19, color=MUTED):
    if key in chart.ICONS:
        chart.icon(s, key, pos, size, color)
    else:
        art = symbol(key, max(2, round(size * s.scale)), color)
        pg.Surface.blit(s, art, art.get_rect(center=s.point(pos)))


def middle(s, label, x, y, size, color=WHITE, family=BOLD, right=False):
    return text(s, label, (x, y - font(size, family).get_height() // 2), size, color, family, right=right)


def center(s, label, r, size=16, color=WHITE, family=BOLD):
    chart.centered(s, shorten(label, max(8, r.w - 8), size, family), *r.center, size, color, family)


class Controls:
    """Keep the current turn state and the common command styling in one place."""

    def __init__(self, app):
        self.app = app
        self.s = app.canvas
        self.battle = app.game.combat
        self.sim = getattr(app, "combat_simulator", False)
        self.paused = self.sim and app.sim_paused
        self.ready = app.combat_input_ready()
        self.auto = app.combat_auto and self.battle.status == "active"
        self.active = self.battle.status == "active" or app.combat_animation is not None

    def button(self, key, label, r, fn, enabled=True, *, plate="tool", on=False, hint=""):
        b = self.app.button(key, label, r, fn, "chart_region", enabled=enabled)
        active = self.app.is_active(b) and enabled
        if plate or active or on:
            chart.plate(
                self.s,
                r,
                plate if enabled and plate else "tool",
                on or active,
                active and self.app.pressed == key,
            )
        if hint:
            self.s.text_regions.append((r, hint))
        return DIM if not enabled else (53, 33, 12) if plate == "primary" else BLUE if active or on else WHITE


def header(c, side):
    s, game, battle = c.s, c.app.game, c.battle
    w = s.get_width()
    h = side.top
    chart.gradient(s, (0, 0, w, h))
    pg.draw.line(s, RULE, (0, h - 1), (w, h - 1), 2)
    title_width = 169 if w < 810 else max(247, min(365, round(w * 0.21)))
    compact = w < 1190
    turn_width = 125 if w < 810 else min(340, max(183, round(w * 0.213)))
    title = R(0, 0, title_width, h)
    title_x = branding.draw_battle_brand(s, title)
    title_room = title_width - title_x - 8
    name = game.system_name(battle.system_id)
    label = "Battle of " + name
    if font(16, "title").size(label)[0] > title_room:
        label = name
    size = 28 if title_width >= 306 else 22
    while size > 14 and font(size, "title").size(label)[0] > title_room:
        size -= 1
    middle(s, shorten(label, title_room, size, "title"), title_x, h // 2 - 13, size, WHITE, "title")
    x1, x2 = title.right, w - turn_width
    for x in (x1, x2):
        pg.draw.line(s, RULE, (x, 11), (x, h - 12))
    midpoint = (x1 + x2) // 2
    for owner, left in ((PLAYER, True), (battle.enemy(PLAYER), False)):
        fleet = battle.fleet(owner, alive=False)
        race = game.race_id if left else getattr(game.opponents.get(owner), "race_id", None)
        ink = combat_art.color_for(c.app, fleet[0]) if fleet else MUTED
        name = game.empire_name_for(owner)
        if name in ("Your fleet", "Enemy fleet") and race in RACES:
            name = RACES[race].default_empire
        sign = 1 if left else -1
        edge = x1 + 15 if left else x2 - 15
        if race in RACES and w >= 960:
            size = h - 22
            r = R(edge if left else edge - size, 11, size, size)
            draw_race_portrait(s, race, r)
            pg.draw.rect(s, ink, r, 1)
            edge += sign * (size + 13)
        space = abs(midpoint - edge) - (23 if compact else 47)
        fs = 14 if w < 810 else 16 if compact else 19
        middle(s, shorten(name, space, fs, BOLD), edge, h // 2 - 11, fs, WHITE, BOLD, not left)
        count = sum(combat_art.condition(unit, c.app.combat_animation)[0] > 0 for unit in fleet)
        label = "units" if any(u.kind in ("missile_base", "combat_drone") for u in fleet) else "ships"
        label = f"{count} {label[:-1] if count == 1 else label}"
        y = h // 2 + 14
        used = middle(s, label, edge, y, 15, ink, "sans", not left).w + 13
        for i in range(min(count, 8, max(0, (space - used) // 18))):
            x = edge + sign * (used + 7 + i * 18)
            pg.draw.polygon(s, ink, [(x - 5, y - 2), (x + 8, y - 2), (x + 5, y + 2), (x - 8, y + 2)])
    chart.centered(s, "VS", midpoint, h // 2, 16, MUTED, "title", 1)
    if w >= 1400:
        for i in (-1, 1):
            pg.draw.line(s, RULE, (midpoint + i * 24, h // 2), (midpoint + i * 50, h // 2))
    turn = "Your turn" if battle.active_owner == PLAYER else "Enemy turn"
    if c.paused:
        turn = "Paused"
    elif not c.active:
        turn = "Result"
    elif c.auto:
        turn = "Auto combat"
    elif battle.active_owner is None:
        turn = "Resolving"
    tx = w - turn_width
    if turn_width >= 285:
        middle(s, f"ROUND {battle.round:02}", tx + 20, h // 2, 17, AMBER, "mono")
        pg.draw.line(s, RULE, (tx + 132, 20), (tx + 132, h - 20))
        pg.draw.circle(s, BLUE if battle.active_owner == PLAYER else AMBER, (tx + 152, h // 2), 4)
        middle(s, turn, tx + 166, h // 2, 17)
    else:
        chart.centered(s, f"ROUND {battle.round:02}", tx + turn_width // 2, h // 2 - 11, 14, AMBER, "mono")
        chart.centered(s, turn, tx + turn_width // 2, h // 2 + 11, 14 if w < 810 else 16, WHITE)


def dock(c):
    s, app, battle = c.s, c.app, c.battle
    w, h = s.get_size()
    y = h - dock_height(w, h)
    chart.gradient(s, (0, y, w, h - y))
    pg.draw.line(s, RULE, (0, y), (w, y), 2)
    ship = battle.ship(app.combat_ship_id)
    hold = c.ready and ship and (battle.can_move(ship) or battle.can_fire(ship) or battle.can_launch(ship))
    orders = [
        (
            "pause",
            "Resume" if c.paused else "Pause" if c.sim else "Menu",
            "Esc",
            "menu",
            app.pause,
            not c.sim or battle.status == "active",
            0.155,
        ),
        (
            "save",
            "Rematch" if c.sim else "Save",
            "R" if c.sim else "F5",
            "save",
            app.rematch if c.sim else app.save_game,
            True,
            0.15,
        ),
    ]
    if c.active:
        orders.extend(
            [
                (
                    "auto",
                    "Take control" if c.auto else "Auto combat",
                    "A",
                    "auto",
                    app.toggle_combat_auto,
                    battle.status == "active",
                    0.218,
                ),
                (
                    "retreat",
                    "Retreat",
                    "",
                    "retreat",
                    app.retreat_request,
                    c.ready and retreat_destination(app.game) is not None,
                    0.15,
                ),
                (
                    "next",
                    "Next ship",
                    "N",
                    "next",
                    app.next_combat_ship,
                    c.ready and bool(battle.ready(PLAYER)),
                    0.18,
                ),
                ("hold", "Done ship", "", "done", lambda: app.combat_action("hold"), bool(hold), 0.147),
            ]
        )
    edge = w - (128 if w < 810 else max(185, min(360, round(0.213 * w))))
    offset = 0
    for index, (key, label, shortcut, glyph, action, enabled, weight) in enumerate(orders):
        left = offset
        offset += round(edge * weight)
        area = R(left + 4, y + 9, offset - left - 8, h - y - 18)
        if w < 810:
            left = (index % 3) * edge // 3
            area = R(left + 3, y + 4 + (index // 3) * 48, edge // 3 - 6, 43)
        if left:
            pg.draw.line(s, RULE, (left, area.y + 6), (left, area.bottom - 6))
        full = label + (" · " + shortcut if shortcut else "")
        tint = c.button("combat_" + key, full, area, action, enabled, plate=None, on=key == "auto" and c.auto)
        fs = 17 if w >= 1410 else 15 if w >= 1090 else 14
        label_width = font(fs, BOLD).size(label)[0]
        badge = 13 + 10 * len(shortcut) if shortcut and area.w >= label_width + 68 + 10 * len(shortcut) else 0
        with_icon = area.w > label_width + 38
        total = (29 if with_icon else 0) + label_width + (badge + 10 if badge else 0)
        x = area.centerx - total // 2
        if with_icon:
            icon(s, glyph, (x + 9, area.centery), 20, tint if not enabled else chart.BLUE)
            x += 29
        if total > area.w - 6:
            center(s, label, area, fs, tint)
        else:
            middle(s, label, x, area.centery, fs, tint)
        if badge:
            rect = R(x + label_width + 10, area.centery - 12, badge, 24)
            pg.draw.rect(s, (59, 91, 117), rect, 1, border_radius=4)
            center(s, shortcut, rect, 14, MUTED, "mono")
    r = R(edge + 12, y + 10, w - edge - 24, h - y - 20)
    if w < 810:
        r = R(edge + 5, y + 22, w - edge - 10, h - y - 44)
    if c.active:
        tint = c.button(
            "combat_end_turn",
            "End combat turn · E",
            r,
            lambda: app.combat_action("end_turn"),
            c.ready,
            plate="primary",
        )
        label = "END COMBAT TURN" if r.w > 206 else "END TURN"
        if r.w > 278:
            cap = R(r.right - 45, r.centery - 13, 27, 26)
            pg.draw.rect(s, (155, 107, 48) if c.ready else RULE, cap, 1, border_radius=4)
            center(s, "E", cap, 15, tint, "mono")
            r = r.inflate(-43, 0).move(-15, 0)
    else:
        label = "Edit fleets" if c.sim else "Return to system"
        tint = c.button("combat_continue", label, r, app.finish_combat, plate="primary")
    center(s, label, r, 19 if r.w >= 276 else 14 if r.w < 160 else 16, tint)


def overlays(c, field):
    s, app, battle = c.s, c.app, c.battle
    x, y = field.left + 12, field.top + 4
    for key, label, width, action, enabled in (
        ("out", "−", 35, lambda: app.zoom_combat(-1), app.combat_zoom > combat_camera.ZOOM_LEVELS[0]),
        ("reset", f"{app.combat_zoom:.0%}", 68, app.reset_combat_camera, True),
        ("in", "+", 35, lambda: app.zoom_combat(1), app.combat_zoom < combat_camera.ZOOM_LEVELS[-1]),
    ):
        r = R(x, y, width, 27)
        color = c.button("combat_zoom_" + key, label, r, action, enabled)
        center(s, label, r, 15, color, "mono")
        x += width + 2
    if c.sim:
        x += 7
        for key, label, fn, width in (
            ("setup_back", "Edit fleets", app.edit_setup, 94),
            ("speed", f"Speed {app.sim_speed}×", app.cycle_speed, 89),
            ("pause", "Resume" if c.paused else "Pause", app.pause, 79),
            ("help", "Help", app.open_info, 58),
        ):
            r = R(x, y, width, 27)
            ink = c.button("sim_" + key, label, r, fn, enabled=key != "pause" or battle.status == "active")
            center(s, label, r, 14, ink)
            x += width + 4
    camera = combat_camera.view(app)
    movable = camera.width < BOARD_COLUMNS or camera.height < battle.rows
    right = field.right - 12
    if movable:
        x = right - 160
        for key, label, dx, dy, enabled in (
            ("left", "←", -3, 0, camera.x > 0),
            ("right", "→", 3, 0, camera.x + camera.width < BOARD_COLUMNS),
            ("up", "↑", 0, -3, camera.y > 0),
            ("down", "↓", 0, 3, camera.y + camera.height < battle.rows),
        ):
            r = R(x, field.bottom - 31, 37, 27)
            ink = c.button("combat_map_" + key, label, r, lambda a=dx, b=dy: app.pan_combat(b, dx=a), enabled)
            center(s, label, r, 16, ink)
            x += 41
        right -= 171
    if battle.projectiles and right > 500:
        middle(s, f"{len(battle.projectiles)} in flight", right, field.bottom - 17, 14, AMBER, "mono", True)
        right -= 138
    r = R(12, field.bottom - 31, min(right - 12, round(field.w * 0.55)), 27)
    effect = app.combat_animation
    log = battle.log[-1] if battle.log else "Combat log"
    if effect and effect.kind == "fire" and effect.elapsed < 0.18:
        log = "Firing…"
    elif effect and effect.kind == "ordnance" and effect.elapsed < 0.4:
        log = "Ordnance advancing…"

    def history():
        note = f"Round {battle.round}   ·   {len(battle.projectiles)} in flight   ·   {combat_projectiles.SPEED} cells per round"
        app.show_resource_detail("Combat log", note + "\n\n" + "\n".join(battle.log[-12:]), "combat_log")

    tint = c.button("combat_log", "Combat log", r, history)
    icon(s, "log", (r.left + 17, r.centery), 15)
    middle(s, shorten(log, r.w - 60, 14), r.x + 33, r.centery, 14, tint, "sans")
    icon(s, "caret", (r.right - 15, r.centery), 12)


def meter(s, r, key, label, amount, maximum, tint):
    x, y = r.left, r.centery - 4
    icon(s, key, (x + 8, y), 16, tint)
    middle(s, label, x + 24, y, 15)
    middle(
        s,
        f"{amount} / {maximum}" if maximum else "—",
        r.right,
        y,
        15,
        WHITE if maximum else DIM,
        "mono",
        True,
    )
    y += 14
    pg.draw.rect(s, (35, 57, 74), (x, y, r.w, 5))
    if maximum:
        pg.draw.rect(s, tint, (x, y, round(r.w * amount / maximum), 5))
    for i in range(1, 10):
        pg.draw.line(s, (5, 18, 31), (x + round(i * r.w / 10), y), (x + round(i * r.w / 10), y + 4))


def card(c, r, ship, selected, sprite_for):
    s, app = c.s, c.app
    compact = r.h < 255
    gap = 13 if r.w < 300 else 21
    x, right = r.left + gap, r.right - gap
    title = "SELECTED SHIP" if selected else "TARGET"
    if ship is None:
        text(s, title, (x, r.y + 12), 14, MUTED, BOLD, 1)
        center(
            s,
            ("Orders complete" if c.ready else "Fleet standing by") if selected else "Select a target",
            r,
            18,
            MUTED,
        )
        return
    planet = combat_planets.planet_for(app.game, ship)
    if planet:
        title = "PLANETARY BASE" if selected else "PLANETARY TARGET"
    elif flagships.is_flagship(c.battle, ship):
        title = "YOUR FLAGSHIP" if selected else "ENEMY FLAGSHIP"
    elif ship.kind == "combat_drone" and selected:
        title = "SELECTED DRONE"
    tint = combat_art.color_for(app, ship)
    if not selected:
        pg.draw.rect(s, (24, 26, 37), r)
    pg.draw.line(s, RULE, r.topleft, r.topright, 2)
    pg.draw.line(s, tint, (r.left + 1, r.top + 16), (r.left + 1, r.top + 51), 3)
    y = r.top + (18 if compact else 23)
    middle(s, title, x, y, 14, tint, BOLD)
    info = R(right - 26, y - 13, 28, 28)
    key = "combat_info_" + ("ship" if selected else "target")
    ink = c.button(
        key,
        "Ship details",
        info,
        lambda: app.inspect_ship(ship.id),
        plate=None,
        hint="Ship details · Right-click a ship to inspect it",
    )
    icon(s, "info", info.center, 17, chart.BLUE if ink == WHITE else ink)
    size = 20 if compact else 24
    name = combat_planets.unit_name(app.game, ship)
    middle(s, shorten(name, right - x, size, BOLD), x, y + size + 4, size)
    meter_height = 29 if r.h < 198 else 34 if compact else 44
    meters = r.bottom - meter_height * 2 - (8 if compact else 16)
    hull, shields = combat_art.condition(ship, app.combat_animation)
    meter(
        s,
        R(x, meters, right - x, meter_height),
        "hull",
        "Hull",
        hull,
        ship.max_hull,
        (117, 222, 184) if selected else tint,
    )
    meter(
        s,
        R(x, meters + meter_height, right - x, meter_height),
        "shield",
        "Shields",
        shields,
        ship.max_shields,
        (114, 177, 255),
    )
    panel = R(x, y + size + 20, right - x, meters - y - size - 22)
    if r.h < 178:
        panel = R(x, y + size + 14, right - x, meters - y - size - 15)
    if panel.h < 21:
        return
    old = s.get_clip()
    s.set_clip(panel)
    for distance in (panel.h // 2 - 6, panel.h // 2 + 6, panel.h // 2 + 18):
        pg.draw.circle(s, (26, 49, 66) if selected else (49, 44, 55), panel.center, max(1, distance), 1)
    for edge, direction in ((panel.left, 1), (panel.right - 1, -1)):
        pg.draw.line(s, RULE, (edge, panel.centery), (edge + direction * panel.w // 10, panel.centery))
    if planet:
        combat_planets.draw_base(
            s,
            app.game,
            ship,
            panel.center,
            tint,
            1 if selected else -1,
            diameter=min(127, panel.h * 0.9),
            destroyed=hull <= 0,
        )
    else:
        pixels = pixel_region(s, panel)
        w, h = pixels.get_size()
        # The same cached assembled design is used in the map and inspector.
        art = sprite_for(ship, tint, min(440, max(94, round(w * 0.93 / geometry.size(ship)[0]))))
        frame = art.get_rect().fit(R(0, 0, round(w * 0.71), round(h * 0.87)))
        frame.center = (w // 2, h // 2)
        art = pg.transform.smoothscale(art, frame.size)
        pixels.blit(art, frame)
        if app.settings["cinematic_combat"] and hull > 0:
            t = app.time if app.settings["animated_background"] else 0
            combat_art.tail(pixels, ship, frame.center, art, t, tint, display=True)
            combat_art.damage_marks(pixels, ship, frame.center, art, t, hull)
    s.set_clip(old)


def fire_label(c, ship, target):
    effect = c.app.combat_animation
    if c.paused:
        return "Paused"
    if effect:
        if effect.destroyed and effect.elapsed >= 0.18:
            return "Target destroyed" if target and target.id == effect.target_id else "Ship lost"
        return {"fire": "Firing", "ordnance": "Ordnance in flight", "launch_projectile": "Launching"}.get(
            effect.kind, "Moving"
        )
    if c.auto:
        return "Auto combat"
    if c.battle.active_owner != PLAYER:
        return "Enemy turn"
    if not ship:
        return "Orders complete"
    if not ship.damage:
        return "Unarmed"
    if ship.id in c.battle.acted:
        return "Weapon spent"
    if not ship.ready_damage:
        return "Weapons recharging"
    if not target:
        return "Select a target"
    if not in_range(ship, target):
        return "Target out of range"
    if not in_range(ship, target, c.battle):
        return "Line of fire blocked"
    return "Fire at target"


def chances(c, ship, target):
    if not ship or not target or not in_range(ship, target, c.battle):
        return None, ""
    rows = []
    values = []
    for weapon, count in Counter(w for w, _ in ship.volley(target, c.battle)).items():
        spec = BEAMS[weapon]
        chance = accuracy_breakdown(c.app.game, ship, target, weapon)
        values.append(chance["chance"])
        details = [f"tracking −{chance.get('tracking', 0)}"]
        if chance.get("move_aim"):
            details.append(f"own movement −{chance['move_aim']}")
        if chance.get("move_evasion"):
            details.append(f"target movement −{chance['move_evasion']}")
        rows.append(f"{count * spec.shots}× {spec.name}  {chance['chance']}%  ({', '.join(details)})")
    if not values:
        return None, ""
    if geometry.blocker(c.battle, ship, target) and any(
        not BEAMS[w].projectile for w, _, _ in ship.ready_weapons
    ):
        rows.append("Beams blocked · only guided ordnance can launch")
    chance = str(min(values)) if min(values) == max(values) else f"{min(values)}–{max(values)}"
    return chance + "%", "  ·  ".join(rows)


def orders(c, r, ship, target):
    s, app, battle = c.s, c.app, c.battle
    pg.draw.line(s, RULE, r.topleft, r.topright, 1)
    gap = 13 if r.w < 300 else 20
    x, right = r.x + gap, r.right - gap
    width = right - x
    reason = action_error(app.game, PLAYER, ship.id, target.id) if ship and target else None
    can_fire = bool(c.ready and ship and target and reason is None)
    carrier = ship and ship.drone_bays
    height = r.h - (35 if carrier else 0)
    cy = r.top + height // 4
    if ship:
        icon(s, "move", (x + 9, cy), 17, chart.BLUE)
        status = (
            f"Moved {ship.steps}" if ship.steps else "Held" if ship.id in battle.moved else f"Move {ship.movement}" if ship.movement else "Stationary"
        )
        middle(s, status, x + 23, cy, 14)
    chance, hint = chances(c, ship, target) if (c.ready or battle.active_owner == PLAYER) else (None, "")
    if chance and target.hull > 0:
        metric = middle(s, chance, right, cy, 17, AMBER, BOLD, True)
        if metric.left > x + 170:
            middle(s, "Hit chance", metric.left - 9, cy, 14, MUTED, "sans", True)
        s.text_regions.append((R(x + 100, cy - 15, width - 100, 30), hint))
    elif ship and target and c.ready and target.hull > 0:
        distance = geometry.distance(ship, target)
        middle(s, f"Range {ship.ready_range}  ·  {distance:.1f} away", right, cy, 14, MUTED, "sans", True)
    bottom = r.bottom - max(8, height // 7)
    h = max(34, round(height * 0.43))
    area = R(x, bottom - h, width, h)
    label = fire_label(c, ship, target)
    if carrier:
        roles = battle.available_drone_roles(ship)
        if getattr(app, "combat_drone_role", None) not in roles:
            app.combat_drone_role = next(iter(roles), None)
        choices = ship.drone_bay_counts
        step = (width + 4) // max(1, len(choices))
        for index, role in enumerate(choices):
            tab = R(x + index * step, area.top - 33, step - 4, 28)
            ink = c.button(
                "combat_drone_" + role,
                role.title(),
                tab,
                lambda value=role: setattr(app, "combat_drone_role", value),
                c.ready and role in roles,
                on=role == app.combat_drone_role,
            )
            center(s, role.title(), tab, 14, ink)
        area.w = (width - 8) // 2
        launch = R(area.right + 8, area.y, area.w, area.h)
        ink = c.button(
            "combat_launch",
            "Launch drones",
            launch,
            lambda: app.combat_action("launch"),
            bool(c.ready and battle.can_launch(ship, app.combat_drone_role)),
        )
        center(s, "Launch drones", launch, 14, ink)
        label = "Fire guns" if can_fire else label
    tint = c.button(
        "combat_fire",
        label,
        area,
        lambda: app.combat_action("fire"),
        can_fire,
        plate="action",
        hint=(reason or hint) if c.ready else "",
    )
    if not carrier and area.w >= 248:
        icon(s, "focus", (area.left + 25, area.centery), 20, BLUE if can_fire else DIM)
    center(s, label, area, 14 if carrier else 17, tint)


def draw(app, regions, results, sprite_for):
    c = Controls(app)
    s = c.s
    r = regions.inspector
    with native_bars(app):
        header(c, regions.field)
        chart.gradient(s, r, chart.PANEL)
        if c.active:
            ship, target = combat_art.selection(app)
            controls = (88 if r.h < 635 else 135) + (35 if ship and ship.drone_bays else 0)
            if r.width < 810 and regions.stacked:
                left = R(r.x, r.top, r.w // 2, r.h - controls)
                right = R(left.right, r.top, r.right - left.right, left.h)
                area = R(r.left, left.bottom, r.w, controls)
            elif regions.stacked:
                left = R(r.x, r.top, r.w // 3, r.h)
                right = R(left.right, r.top, left.w, r.h)
                area = R(right.right, r.centery - controls // 2, r.right - right.right, controls)
            else:
                left = R(r.x, r.y, r.w, (r.h - controls) // 2)
                right = R(r.x, left.bottom, r.w, left.h)
                area = R(r.x, right.bottom, r.w, r.bottom - right.bottom)
            card(c, left, ship, True, sprite_for)
            card(c, right, target, False, sprite_for)
            orders(c, area, ship, target)
        else:
            results(app, r)
        pg.draw.line(s, RULE, r.topleft, r.bottomleft, 1)
        dock(c)
        overlays(c, regions.field)
