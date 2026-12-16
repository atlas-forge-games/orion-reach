"""Six research fields with three choices per tier; classic campaign support."""

import math
import pygame as pg

from . import hyperlanes, race_victory, research_art
from .fleet_art import ship_icon
from .production import HULL_TECHNOLOGIES
from .research import BRANCHES, TECHNOLOGIES, TIER_NAMES, branch_tiers, choices
from .research_fields import is_modern
from .buildings import BUILDINGS
from .building_art import draw_building_art
from .console_theme import console_frame, draw_console_icon, header_plate
from .ui import CYAN, FAINT, GOLD, INK, LINE, MUTED, PANEL, font, panel, paragraph, shorten, text, wrapped_lines


FIELD_ICONS = {
    'power': 'reactor', 'physics': 'reticle', 'starships': 'rocket',
    'construction': 'factory', 'biology': 'dna', 'computers': 'relic_scan',
}


def draw_research(app):
    from .improvements_view import draw_improvements, draw_research_tabs
    if app.campaign_page and app.campaign_page.side:
        return draw_directorate(app)
    if app.research_mode == 'improvements':
        draw_improvements(app)
    elif app.research_overview:
        draw_field_overview(app)
    else:
        draw_branch_detail(app)
    draw_research_tabs(app)


def project_eta(game, technology, rate):
    state = game.technology
    cost = state.project_cost if state.project and state.project.id == technology.id else technology.cost
    remaining = max(0, cost - state.progress - game.research)
    if not remaining:
        return "Ready now"
    if not rate:
        return "No RP output"
    turns = math.ceil(remaining / rate)
    return f"{turns} {'turn' if turns == 1 else 'turns'}"


def research_rate(game):
    return max(0, game.empire_rates[1]-race_victory.research_reservation(game))


def output_caption(game):
    reserved = race_victory.research_reservation(game)
    if reserved:
        return f"after up to {reserved} RP to legacy"
    diverted = sum(hyperlanes.allocations(game, "player").values())
    return f"after {diverted} RP to hyperlanes" if diverted else ""


def draw_research_points(surface, rect, points, cost, rate, note):
    if getattr(surface, "layout", None):
        slot = surface.slot(rect)
        with surface.native_space():
            return draw_research_points(surface, slot, points, cost, rate, note)
    amount = f"{points:,} / {cost:,} RP" if cost else f"{points:,} RP banked"
    output = f"+{rate:,} RP / turn"
    text_area = rect.copy()
    if note:
        text(surface, shorten(note, rect.w, 14), (rect.x, rect.bottom-17), 14, MUTED)
        text_area.h -= 20
    if cost:
        track = pg.Rect(rect.x, text_area.bottom-17, rect.w, 14)
        console_frame(surface, track, compact=True, enabled=False)
        inside = track.inflate(-6, -6)
        inside.w = round(inside.w*points/cost)
        if inside.w:
            pg.draw.rect(surface, CYAN, inside, border_radius=2)
        text_area.h -= 20

    size, rate_size, gap = 28, 21, 28
    if font(size).size(amount)[0]+gap+font(rate_size).size(output)[0] <= rect.w:
        top = text_area.centery-font(size).get_height()//2
        text(surface, amount, (rect.x, top), size, INK)
        text(surface, output, (rect.x+font(size).size(amount)[0]+gap,
                               top+font(size).get_ascent()-font(rate_size).get_ascent()), rate_size, CYAN)
    else:
        size = 22
        rate_size = 14 if note and cost else 16
        rate_height = font(rate_size).get_height()
        while size > 14 and (font(size).size(amount)[0] > rect.w
                             or font(size).get_height()+4+rate_height > text_area.h):
            size -= 1
        height = font(size).get_height()+4
        top = text_area.centery-(height+rate_height)//2
        text(surface, shorten(amount, rect.w, size), (rect.x, top), size, INK)
        text(surface, shorten(output, rect.w, rate_size), (rect.x, top+height), rate_size, CYAN)


def draw_project_summary(app, rate, top=190):
    surface, game = app.canvas, app.game
    state = game.technology
    active, cost = state.project, state.project_cost
    points = game.research
    panel(surface, (64, top, 1312, 96))
    text(surface, "CURRENT PROJECT", (84, top+11), 14, MUTED, "mono", 1)
    if active:
        points = min(cost, state.progress+points)
        text(surface, shorten(active.name, 626, 25), (83, top+39), 25, INK)
        app.button("research_show_active", "View", (732, top+29, 102, 40), app.show_research_project)
        if state.active:
            app.technology_info_region(active.id, (83, top+29, 751, 56))
    else:
        available = any(state.status(t) == "available" and t != "ascension_theory" for t in TECHNOLOGIES)
        prompt = "Choose your next discovery" if available else "Improve your existing equipment"
        text(surface, shorten(prompt, 745, 23), (83, top+35), 23, GOLD)
        if state.completed:
            latest = f"Latest discovery: {TECHNOLOGIES[state.completed[-1]].name}"
            text(surface, shorten(latest, 745, 14), (84, top+68), 14, MUTED)
    pg.draw.line(surface, LINE, (862, top+15), (862, top+81))
    draw_research_points(surface, pg.Rect(885, top+9, 466, 78), points, cost, rate, output_caption(game))


def draw_choice_row(app, technology, rect):
    """Left-click selects immediately; right-click inspects any technology."""
    surface, game = app.canvas, app.game
    r = pg.Rect(rect)
    status = game.technology.status(technology.id)
    disabled = technology.id == "ascension_theory" and "science" not in game.victory_conditions
    label = {"active": "Researching", "discovered": "Discovered", "excluded": "Not chosen",
             "locked": "Complete all branches" if technology.id == "ascension_theory" else "Locked",
             "available": "" if game.technology.project else "Choose →"}[status]
    if disabled:
        label = "Disabled in setup"
    color = GOLD if status == "active" else CYAN if status in ("available", "discovered") else FAINT
    if disabled:
        color = FAINT
    button = app.button(f"research_choose_{technology.id}", "", r,
                        lambda: app.research_request(technology.id), "hotspot",
                        enabled=game.research_error(technology.id) is None)
    app.technology_info_region(technology.id, r)
    if app.is_active(button) and button.enabled:
        pg.draw.rect(surface, (25, 46, 55), r.inflate(-2, -2), border_radius=2)
    name_width = r.w-36-font(14).size(label)[0]
    text(surface, shorten(technology.name, name_width, 16), (r.x+10, r.y+3), 16, color)
    if label:
        text(surface, label, (r.right-10, r.y+5), 14, color, right=True)


def draw_tier_meter(surface, rect, tiers, current, completed, accent=CYAN):
    """Fill discovered tiers and outline the current tier, including in older saves with gaps."""
    if getattr(surface, 'layout', None):
        slot = surface.slot(rect)
        with surface.native_space():
            return draw_tier_meter(surface, slot, tiers, current, completed, accent)
    rect = pg.Rect(rect)
    face = font(14, 'mono')
    width = min(136, rect.w-face.size('Tier')[0]-8)
    track = pg.Rect(0, 0, width, min(rect.h, 22))
    track.midright = rect.midright
    text(surface, 'Tier', (track.left-8, track.centery-face.get_height()//2), 14, MUTED, 'mono', right=True)
    pg.draw.rect(surface, LINE, track, border_radius=3)
    inside = track.inflate(-4, -4)
    gap = 2
    span = inside.w+gap
    for i, tier in enumerate(tiers):
        left = inside.left+i*span//len(tiers)
        right = inside.left+(i+1)*span//len(tiers)-gap
        segment = pg.Rect(left, inside.y, right-left, inside.h)
        pg.draw.rect(surface, (37, 95, 112) if tier in completed else (12, 27, 35), segment)
        if tier == current and tier not in completed:
            pg.draw.rect(surface, accent, segment, 1)
    number = str(current)
    number_face = font(14, 'mono_bold')
    text(surface, number, (track.centerx-number_face.size(number)[0]//2,
                           track.centery-number_face.get_height()//2), 14, INK, 'mono_bold')


def draw_field_overview(app):
    if is_modern(BRANCHES):
        return draw_six_fields(app)
    surface, game = app.canvas, app.game
    state = game.technology
    app.chrome("RESEARCH DIRECTORATE")
    app.button("research_back", "← Back · R", (64, 124, 195, 46), app.close_research, "ghost")
    text(surface, "Research fields", (290, 128), 32, INK, "title")
    rate = research_rate(game)
    draw_project_summary(app, rate)
    for index, branch in enumerate((*BRANCHES.values(), None)):
        x, y, width, height = 64+(index % 2)*668, 302+(index // 2)*104, 644, 96
        if branch is None:
            from .race_victory import spec_for, PROJECT_TECHS
            from .victory import race_goal
            goal, spec = race_goal(game), spec_for(game)
            panel(surface, (x, y, width, height), (10, 24, 32), LINE)
            text(surface, "Civilization legacy", (x+14, y+8), 18, GOLD)
            text(surface, "ON" if "race" in game.victory_conditions else "OFF", (x+width-14, y+11), 11, CYAN, right=True)
            text(surface, goal.title if goal else "Race-specific objectives", (x+17, y+40), 16, INK)
            caption = f"Unlock installation after {PROJECT_TECHS} technologies · Objectives →" if spec else "Discover every forgotten hyperlane · Objectives →"
            text(surface, caption, (x+17, y+71), 11, MUTED)
            app.button("research_legacy_objectives", "", (x+1, y+1, width-2, height-2), app.open_objectives, "hotspot")
            continue
        tier, tiers = state.next_tier(branch.id), branch_tiers(branch.id)
        options = choices(branch.id, tier)
        completed = state.completed_tiers(branch.id)
        complete = all(t in completed for t in tiers)
        active = next((t for t in options if t.id == state.active), None)
        panel(surface, (x, y, width, height), (10, 24, 32), GOLD if active else LINE)
        header_plate(surface, (x+6, y+5, 278, 27), branch.name, size=17, color=GOLD if active else INK)
        draw_tier_meter(surface, (x+291, y+6, 148, 25), tiers, tier, completed, GOLD if active else CYAN)
        candidate = active or options[0]
        cost = state.project_cost if active else candidate.cost
        budget = "COMPLETE" if complete else f"{cost} RP · {project_eta(game, candidate, rate)}"
        text(surface, shorten(budget, width-459, 11), (x+width-14, y+11), 11, CYAN if complete else MUTED, right=True)
        app.button(f"research_branch_{branch.id}", "", (x+1, y+1, width-2, 32),
                   lambda b=branch.id: app.select_research_branch(b), "hotspot")
        for row, technology in enumerate(options):
            draw_choice_row(app, technology, (x+7, y+38+row*27, width-14, 25))

    app.button("research_save", "Save · F5", (64, 835, 172, 44), app.save_game)
    if not app.campaign_page:
        app.button("research_pause", "Menu", (250, 835, 132, 44), app.pause)
    text(surface, shorten("Left-click to choose or switch · Right-click a technology for information", 404, 12, "sans"), (409, 830), 12, MUTED)
    text(surface, shorten("Invested RP transfers · Only completed choices are permanent", 404, 11, "sans"), (409, 853), 11, FAINT)


def technology_kind(identifier):
    if any(b.enabled and b.technology == identifier for b in BUILDINGS.values()):
        return 'BUILDING'
    if identifier in HULL_TECHNOLOGIES.values():
        return 'HULL'
    from .megastructures import MEGASTRUCTURES, required_technology
    if any(required_technology(key) == identifier for key in MEGASTRUCTURES):
        return 'SYSTEM PROJECT'
    from .designs import MODULES
    if any(m.technology == identifier for m in MODULES.values()):
        return 'SHIP MODULE'
    return 'EMPIRE IMPROVEMENT'


def draw_six_fields(app):
    surface, game = app.canvas, app.game
    state = game.technology
    app.chrome('RESEARCH DIRECTORATE')
    app.button('research_back', '← Back · R', (64, 124, 195, 46), app.close_research, 'ghost')
    text(surface, 'Six fields of discovery', (290, 128), 32, INK, 'title')
    draw_project_summary(app, research_rate(game))
    for index, branch in enumerate(BRANCHES.values()):
        x, y, width, height = 64+(index % 2)*668, 304+(index // 2)*168, 644, 158
        tier, tiers = state.next_tier(branch.id), branch_tiers(branch.id)
        options = choices(branch.id, tier)
        active = state.active in {t.id for t in options}
        panel(surface, (x, y, width, height), (10, 24, 32), GOLD if active else LINE)
        accent = GOLD if active else CYAN
        header_plate(surface, (x+6, y+6, width-205, 28), branch.name, size=18, color=GOLD if active else INK,
                     icon=FIELD_ICONS[branch.id], icon_color=accent)
        draw_tier_meter(surface, (x+width-191, y+7, 176, 26), tiers, tier, state.completed_tiers(branch.id), accent)
        app.button('research_branch_'+branch.id, '', (x+1, y+1, width-2, 37),
                   lambda b=branch.id: app.select_research_branch(b), 'hotspot')
        text(surface, branch.description, (x+15, y+44), 11, MUTED)
        for row, technology in enumerate(options):
            draw_choice_row(app, technology, (x+7, y+65+row*28, width-14, 27))
    app.button('research_save', 'Save · F5', (64, 835, 172, 44), app.save_game)
    if not app.campaign_page:
        app.button('research_pause', 'Menu', (250, 835, 132, 44), app.pause)


def draw_branch_detail(app):
    surface, game = app.canvas, app.game
    state = game.technology
    rate = research_rate(game)
    branch = BRANCHES[app.research_branch]
    tiers = branch_tiers(branch.id)
    app.research_tier = min(app.research_tier, tiers[-1])
    selected_tier = app.research_tier
    app.chrome("RESEARCH DIRECTORATE")
    app.button("research_back", "← Back · R", (64, 124, 195, 46), app.close_research, "ghost")
    app.button("research_fields", "All fields", (274, 124, 182, 46), app.show_research_overview, "ghost")
    text(surface, "Research & discovery", (64, 190), 43, INK, "title")
    text(surface, "Choose one technology per tier. Completing it unlocks all choices in the next tier.",
         (66, 251), 14, MUTED)

    draw_project_summary(app, rate, top=292)

    modern = is_modern(BRANCHES)
    project_branch = TECHNOLOGIES[state.active].branch if state.active else None
    for index, item in enumerate(BRANCHES.values()):
        y = 419+index*44
        selected = item.id == branch.id
        panel(surface, (64, y, 318, 39), (21, 38, 47) if selected else PANEL, GOLD if selected else LINE)
        if selected:
            pg.draw.rect(surface, GOLD, (64, y, 3, 39))
        count, total = len(state.completed_tiers(item.id)), len(branch_tiers(item.id))
        if modern:
            draw_console_icon(surface, FIELD_ICONS[item.id], (76, y+7), 24, GOLD if item.id == project_branch else CYAN)
        else:
            text(surface, f"{index+1:02}", (79, y+13), 10, GOLD if selected else FAINT, "mono")
        text(surface, item.name, (110, y+10), 15, INK if selected else MUTED)
        text(surface, f"{count}/{total}", (365, y+13), 10, CYAN if count else FAINT, "mono", right=True)
        app.button(f"research_branch_{item.id}", "", (64, y, 318, 39),
                   lambda identifier=item.id: app.select_research_branch(identifier), "hotspot")

    text(surface, branch.name, (408, 414), 25, INK, "title")
    text(surface, f"{len(tiers)} TIERS", (1375, 428), 10, FAINT, "mono", right=True)
    text(surface, shorten(branch.description, 950, 13), (409, 452), 13, MUTED)
    pitch = min(196, 968/len(tiers))
    for tier in tiers:
        x = round(408+(tier-1)*pitch)
        width = round(pitch)-10
        options = choices(branch.id, tier)
        completed = tier in state.completed_tiers(branch.id)
        active = state.active in {t.id for t in options}
        available = any(state.status(t.id) == "available" for t in options)
        label = "Complete" if completed else "Researching" if active else "Available" if available else "Locked"
        if len(tiers) > 5:
            label = "Done" if completed else "Active" if active else "Open" if available else "Locked"
        app.button(f"research_tier_{tier}", f"{TIER_NAMES[tier-1]} · {label}", (x, 482, width, 40),
                   lambda t=tier: app.select_research_tier(t), "tab_active" if tier == selected_tier else "tab")
        if tier < tiers[-1]:
            pg.draw.line(surface, LINE, (x+width, 501), (x+round(pitch)-2, 501), 2)

    text(surface, f"TIER {TIER_NAMES[selected_tier-1]} / CHOOSE ONE", (409, 539), 10, GOLD, "mono", 1)
    options = choices(branch.id, selected_tier)
    card_pitch = 968/len(options)
    for index, technology in enumerate(options):
        width = round(card_pitch)-12
        x, y = round(408+index*card_pitch), 559
        status = state.status(technology.id)
        color = CYAN if status == "discovered" else GOLD if status == "active" else LINE
        panel(surface, (x, y, width, 246), (14, 29, 38) if status in ("active", "discovered") else PANEL, color)
        app.technology_info_region(technology.id, (x, y, width, 246))
        text(surface, technology_kind(technology.id), (x+15, y+12), 9, GOLD, 'mono')
        for line, title in enumerate(wrapped_lines(technology.name, width-30, 18)[:2]):
            text(surface, title, (x+15, y+33+line*21), 18, MUTED if status == 'excluded' else INK)
        hull = next((kind for kind, tech in HULL_TECHNOLOGIES.items() if tech == technology.id), None)
        building = next((b for b in BUILDINGS.values() if b.enabled and b.technology == technology.id), None)
        illustrated = research_art.draw(app, technology.id, (x+width-96, y+74, 80, 64))
        if building and not illustrated:
            draw_building_art(surface, building.id, (x+width-96, y+74, 80, 64))
        elif hull and not illustrated:
            ship_icon(surface, (x+width-52, y+106), .95, kind=hull, race=app.game.race_id)
        # Art and short effect preview are separate from the complete right-click details.
        detail_width = width-120 if illustrated or building or hull else width-30
        lines = wrapped_lines(technology.description, detail_width, 12)
        for line, content in enumerate(lines[:6]):
            if line == 5 and len(lines) > 6:
                content = shorten(content+' …', detail_width, 12)
            text(surface, content, (x+15, y+82+line*17), 12, MUTED)
        label = {"discovered": "Discovered", "active": "Researching", "excluded": "Not chosen",
                 "locked": "Earlier tiers required", "available": "Switch technology" if state.project else "Choose technology"}[status]
        reason = game.research_error(technology.id)
        app.button(f"research_choose_{technology.id}", label, (x+15, y+183, width-30, 35),
                   lambda identifier=technology.id: app.research_request(identifier), enabled=reason is None)
        cost = state.project_cost if status == "active" else technology.cost
        text(surface, f"{cost} RP", (x+width-15, y+12), 10, CYAN, "mono", right=True)
        caption = ("Completed choice is permanent" if status in ("discovered", "excluded") else
                   "Switch freely until discovery" if status in ("active", "available") else
                   "Any choice opens the next tier")
        if selected_tier == tiers[-1] and status == "available":
            caption = "Any choice completes this field"
        text(surface, caption, (x+15, y+228), 10, FAINT)

    app.button("research_save", "Save · F5", (64, 835, 172, 44), app.save_game)
    if not app.campaign_page:
        app.button("research_pause", "Menu", (250, 835, 132, 44), app.pause)
    text(surface, shorten("Your civilization legacy is tracked in Objectives.", 404, 12, "sans"), (409, 828), 12, MUTED)
    text(surface, shorten("PgUp / PgDn: browse tiers · Right-click a technology for information", 404, 10, "sans"), (409, 851), 10, FAINT)


def draw_technology_info(app, identifier):
    """Read-only, paginated details for every choice, including both alternatives."""
    surface, game = app.canvas, app.game
    state, technology = game.technology, TECHNOLOGIES[identifier]
    status = state.status(identifier)
    cost = state.project_cost if status == 'active' else technology.cost
    alternatives = [t.name for t in choices(technology.branch, technology.tier) if t.id != identifier]
    notes = [technology.description]
    buildings = [b for b in BUILDINGS.values() if b.enabled and b.technology == identifier]
    for building in buildings:
        notes.append(f'BUILD: {building.name} · {building.resource_cost} Resources · {building.work_cost} work · one slot.')
        notes.append(building.effect_text('Average') + f' · {building.energy_use} energy · {building.maintenance} CR upkeep.')
        if building.workforce_text('Average'):
            notes.append(building.workforce_text('Average'))
    if buildings:
        notes.append('Research unlocks construction. Benefits begin only when the facility is completed and operating. Existing buildings remain unchanged.')
    from .megastructures import MEGASTRUCTURES, required_technology
    for spec in MEGASTRUCTURES.values():
        required = required_technology(spec.id)
        if required == identifier:
            notes.append(f'Unlocks the {spec.name} system project.')
        elif not required and technology.branch == spec.branch and technology.tier == spec.tier:
            notes.append(f'Any choice in this tier unlocks the {spec.name} system project.')
    if identifier == 'ascension_theory' and 'science' not in game.victory_conditions:
        notes.append('Ascension Theory is retired and replaced by civilization legacies.')
    elif status == 'available':
        available = game.research+state.progress
        notes.append(f'Selecting applies up to {min(cost, available)} RP: {state.progress} invested and {game.research} banked.')
        if available >= cost:
            notes.append(f'Discovered immediately; {available-cost} RP remains banked.')
        else:
            notes.append('Until discovery, switching transfers all invested RP to the new choice.')
    elif status == 'active':
        notes.append(f'{state.progress} / {cost} RP invested. Switching transfers all invested RP.')
    elif status == 'discovered':
        notes.append('Already discovered. This completed choice is permanent.')
    else:
        notes.append(state.choice_error(identifier))
    if alternatives:
        notes.append('Other choices in this tier: ' + '; '.join(alternatives) + '.')
        notes.append('Completing one choice excludes normal research of the others. A Research Array may later recover an omitted discovery.')
    if technology.branch in BRANCHES:
        notes.append('Any completed choice opens the next tier. Tier access has no specific prerequisites; equipment still needs a compatible hull.')
    name = BRANCHES[technology.branch].name if technology.branch in BRANCHES else 'Ascension'
    tier = 'FINALE' if technology.branch == 'ascension' else f'TIER {TIER_NAMES[technology.tier-1]}'
    x, y, width, height = 240, 75, 960, 750
    panel(surface, (x, y, width, height), PANEL, GOLD)
    text(surface, f'{name.upper()} · {tier} · {technology_kind(identifier)}', (x+30, y+23), 10, GOLD, 'mono')
    text(surface, shorten(technology.name, 700, 28, 'title'), (x+29, y+48), 28, INK, 'title')
    label = {'available': 'Available', 'active': 'Researching', 'discovered': 'Discovered', 'excluded': 'Not chosen', 'locked': 'Locked'}[status]
    text(surface, f'{cost} RP · {label}', (x+30, y+96), 14, CYAN)
    preview = (x+777, y+40, 145, 95)
    if not research_art.draw(app, identifier, preview, animate=True):
        if buildings:
            draw_building_art(surface, buildings[0].id, preview)
        else:
            hull = next((h for h,t in HULL_TECHNOLOGIES.items() if t == identifier), None)
            if hull:
                from .fleet_art import ship_portrait
                ship_portrait(surface, preview, hull, race=game.race_id)
    rows = []
    for note in notes:
        rows.extend(wrapped_lines(note, width-60, 15))
        rows.append('')
    per_page = 21
    pages = max(1, (len(rows)+per_page-1)//per_page)
    page = min(pages-1, max(0, app.dialog.get('technology_page', 0)))
    for row, line in enumerate(rows[page*per_page:(page+1)*per_page]):
        text(surface, line, (x+30, y+150+row*23), 15, MUTED if not line.startswith('BUILD:') else CYAN)
    if pages > 1:
        app.button('technology_info_previous', '←', (x+30, y+653, 52, 35), lambda: app.dialog.update(technology_page=page-1), enabled=page > 0)
        text(surface, f'{page+1} / {pages}', (x+97, y+664), 12, MUTED)
        app.button('technology_info_next', '→', (x+155, y+653, 52, 35), lambda: app.dialog.update(technology_page=page+1), enabled=page < pages-1)
    text(surface, 'Information only · Research orders are unchanged', (x+30, y+710), 11, FAINT)
    app.button('dialog_close', 'Close · Esc', (x+720, y+690, 210, 40), app.cancel_dialog)


def draw_directorate(app):
    """Display every current choice. Inspection never calls the simulation."""
    from . import campaign_ui as ui, galaxy_chrome as chart
    from .galaxy_layout import split_row

    s, game = app.canvas, app.game
    state = game.technology
    body, side = ui.heading(app, "Research", back=("research_back", "Back", app.close_research))
    right = body.right - ui.GUTTER
    ui.button(app, "research_save", "Save · F5", (right - 131, body.top + 9, 131, 34), app.save_game)
    from .improvements_view import draw_research_tabs

    draw_research_tabs(app)
    grid = []
    preview = None
    cols = split_row(ui.GUTTER, body.y + 134, body.w - 2 * ui.GUTTER, (body.h - 181) // 3, 2, 20)
    for i, branch in enumerate(BRANCHES.values()):
        r = cols[i % 2].move(0, i // 2 * (cols[0].h + 16))
        tier = state.next_tier(branch.id)
        name = app.button(
            "research_branch_" + branch.id,
            branch.name,
            (r.x, r.y, r.w, 48),
            lambda k=branch.id: app.select_research_branch(k),
            "chart_region",
        )
        rows = []
        for j, tech in enumerate(choices(branch.id, tier)):
            y = r.y + 48 + round(j * (r.h - 48) / 3)
            row = pg.Rect(r.x, y, r.w, r.y + 48 + round((j + 1) * (r.h - 48) / 3) - y)
            b = app.button(
                "research_choose_" + tech.id,
                tech.name,
                row,
                lambda k=tech.id: app.research_request(k),
                "chart_region",
                enabled=game.research_error(tech.id) is None,
            )
            app.technology_info_region(tech.id, row)
            if app.is_active(b) or (not app.keyboard_mode and not app.dialog and row.collidepoint(app.mouse)):
                preview = tech
            rows.append((tech, row))
        grid.append((branch, name, tier, rows))
    selection = preview or TECHNOLOGIES.get(state.active)
    for branch, button, tier, rows in grid:
        r = button.rect
        focus = selection and selection.branch == branch.id
        color = CYAN if focus else chart.BLUE
        chart.gradient(s, r, chart.LIGHT if focus or app.is_active(button) else chart.BAR, horizontal=True)
        draw_console_icon(s, FIELD_ICONS[branch.id], (r.x + 13, r.y + 9), 30, color)
        ui.label(
            s, branch.name, r.x + 54, r.centery, 19 if r.w > 465 else 16, INK, "sans_bold", width=r.w - 202
        )
        ui.label(s, "Tier " + str(tier), r.right - 136, r.centery, 14, chart.MIST, "sans_bold")
        tiers = branch_tiers(branch.id)
        completed = state.completed_tiers(branch.id)
        for t, slot in zip(tiers, split_row(r.right - 84, r.centery - 3, 70, 6, len(tiers), 2)):
            s.fill(chart.GREEN if t in completed else CYAN if t == tier else chart.RULE, slot)
        for tech, row in rows:
            status = state.status(tech.id)
            chosen = selection == tech
            ui.row(s, row, chosen)
            state_label = {
                "active": "Researching",
                "discovered": "Discovered",
                "locked": "Locked",
                "excluded": "Not chosen",
            }.get(status)
            space = 43
            if state_label:
                c = chart.GREEN if status in ("active", "discovered") else chart.MIST
                caption = ui.label(
                    s, state_label, row.right - 15, row.centery, 14, c, "sans_bold", right=True
                )
                space = caption.w + 34
            else:
                chart.icon(s, "chev", (row.right - 21, row.centery), 16, chart.BLUE)
            fg = CYAN if chosen else chart.MIST if status in ("excluded", "locked") else MUTED
            ui.label(
                s,
                tech.name,
                row.x + 18,
                row.centery,
                17,
                fg,
                "sans_bold" if chosen else "sans",
                width=row.w - space - 18,
            )
    draw_project_inspector(app, side, selection)


def draw_project_inspector(app, side, tech):
    from . import campaign_ui as ui, galaxy_chrome as chart
    from .fleet_art import ship_portrait

    s, game = app.canvas, app.game
    state, rate = game.technology, research_rate(game)
    x, w, top = side.x + 24, side.w - 48, side.y
    right = x + w
    art = pg.Rect(x, top + 59, w, 221)
    ui.stars(s, pg.Rect(side.x + 1, top, side.w - 1, 295))
    improvement = state.project if tech is None and state.active_improvement else None
    current = bool(improvement or (tech and tech.id == state.active))
    ui.cap(s, "Current project" if current else "Project preview" if tech else "Research", x, top + 32, GOLD)
    ui.rule(s, x, top + 51, 60, GOLD)
    if note := output_caption(game):
        ui.label(s, note, x, top + 294, 14, GOLD, width=w)
    if improvement:
        from . import improvements
        from .building_art import load_module_art

        key = research_art.equipment(improvement.module)
        if not research_art.draw(app, key, art, animate=True):
            source = load_module_art(improvement.module)
            if source:
                ui.artwork(s, source, art)
            else:
                draw_console_icon(s, "upgrade", (art.centerx - 58, art.centery - 58), 116, CYAN)
        spec = improvements.targets()[improvement.module]
        track = improvements.track_name(improvement.module, improvement.track)
        cost = state.project_cost
        points = min(cost, state.progress + game.research)
        ui.label(s, spec.name, x, top + 333, 26, INK, "title", width=w)
        ui.label(s, f"{track}  ·  Level {improvement.level}", x, top + 370, 16, chart.BLUE, width=w)
        ui.label(s, f"{points:,} / {cost:,} RP", x, top + 415, 19, INK, "sans_bold", width=w - 117)
        ui.label(s, f"+{rate:,} RP / turn", right, top + 415, 15, chart.GREEN, "sans_bold", right=True)
        ui.meter(s, x, top + 442, w, points / cost)
        ui.label(s, project_eta(game, improvement, rate), x, top + 473, 16, chart.MIST)
        ui.section(s, "Improvement", x, top + 520, w)
        before, after = (
            100 * improvements.benefit(level, improvement.track)
            for level in (improvement.level - 1, improvement.level)
        )
        caption = "Cost reduction" if improvement.track == "manufacturing" else "Total bonus"
        ui.label(s, f"{caption}   {before:.1f}% → {after:.1f}%", x, top + 561, 17, INK, width=w)
        ui.button(
            app,
            "research_show_active",
            "View active improvement",
            (x, side.bottom - 63, w, 42),
            app.show_research_project,
            "info",
        )
        return
    if tech is None:
        draw_console_icon(s, "research", (side.centerx - 58, top + 111), 116, chart.BLUE)
        ui.label(s, "Choose a discovery", x, top + 339, 26, INK, "title", width=w)
        ui.label(s, f"{game.research:,} RP banked", x, top + 403, 21, GOLD, "sans_bold", width=w)
        ui.label(s, f"+{rate:,} RP / turn", x, top + 448, 18, chart.GREEN)
        paragraph(
            s,
            "Point to a technology to preview its benefits. Select one to begin research.",
            (x, top + 508),
            w,
            16,
            MUTED,
            25,
        )
        return
    buildings = [b for b in BUILDINGS.values() if b.enabled and b.technology == tech.id]
    hull = next((h for h, t in HULL_TECHNOLOGIES.items() if t == tech.id), None)
    if not research_art.draw(app, tech.id, art, animate=True):
        if buildings:
            from .building_art import load_building_art

            source = load_building_art(buildings[0].id)
            if source:
                ui.artwork(s, source, art)
            else:
                draw_building_art(s, buildings[0].id, art)
        elif hull:
            ship_portrait(s, art, hull, race=app.game.race_id)
        else:
            draw_console_icon(
                s, FIELD_ICONS.get(tech.branch, "research"), (art.centerx - 65, art.centery - 65), 130, CYAN
            )
    app.technology_info_region(tech.id, (x, top + 59, w, 330))
    size = next((n for n in range(29, 17, -1) if font(n, "title").size(tech.name)[0] <= w), 18)
    ui.label(s, tech.name, x, top + 333, size, INK, "title", width=w)
    ui.label(s, f"{BRANCHES[tech.branch].name}  ·  Tier {tech.tier}" if tech.branch in BRANCHES else "Ascension", x, top + 370, 16, chart.BLUE, width=w)
    cost = state.project_cost if current else tech.cost
    status = state.status(tech.id)
    value = min(cost, game.research + state.progress) if status in ("active", "available") else 0
    progress = f"{value:,} / {cost:,} RP" if current else f"{cost:,} RP"
    ui.label(s, progress, x, top + 415, 19, INK, "sans_bold", width=w - 117)
    eta = project_eta(game, tech, rate)
    ui.label(
        s,
        f"+{rate:,} RP / turn" if current else eta if status == "available" else status.title(),
        right,
        top + 415,
        15,
        chart.GREEN,
        "sans_bold",
        right=True,
        width=115,
    )
    ui.meter(s, x, top + 442, w, 1 if status == "discovered" else value / cost)
    note = eta if current else f"{value:,} RP would carry over" if status == "available" else status.title()
    ui.label(s, note, x, top + 473, 16, chart.MIST, width=w)
    ui.section(s, "Unlocks" if buildings or hull else "Effects", x, top + 520, w)
    details = building_effects(game, buildings[0]) if len(buildings) == 1 else ()
    if buildings:
        ui.label(s, buildings[0].name, x, top + 557, 19, INK, "sans_bold", width=w)
    if details:
        from .colony_icons import draw_icon

        for i, (symbol, fact) in enumerate(details):
            y = top + 598 + i * 34
            draw_icon(s, symbol, (x + 12, y), 23)
            ui.label(s, fact, x + 37, y, 16, INK, width=w - 37)
    else:
        y = top + (583 if buildings else 542)
        for part in wrapped_lines(tech.description, w, 16):
            if y + 20 > side.bottom - (76 if current else 17):
                break
            text(s, part, (x, y), 16, MUTED)
            y += 23
    if current:
        button = ui.button(
            app,
            "research_show_active",
            "View current project",
            (x, side.bottom - 63, w, 42),
            app.show_research_project,
            "info",
        )
        app.technology_info_region(tech.id, button.rect)


def building_effects(game, spec):
    """Base values from the active balance profile, before local production modifiers."""
    from .research import building_maintenance

    if spec.special_effect or spec.energy_per_resource:
        return ()
    rows = []
    for symbol, amount, unit, bonus, role in (
        ("industry", spec.industry, "industry", spec.industry_per_worker, "worker"),
        ("research", spec.research, "RP", spec.research_per_scientist, "scientist"),
        ("food", spec.food, "food", spec.food_per_farmer, "farmer"),
        ("credits", spec.income, "CR", spec.income_per_population, "billion residents"),
        ("resources", spec.resources, "resources", spec.resources_per_miner, "miner"),
    ):
        if amount:
            label = f"+{amount:g} base {unit}"
            if bonus:
                label += f"   +{bonus:g} per {role}"
            rows.append((symbol, label))
    if spec.energy_output:
        rows.append(("energy", f"+{spec.energy_output:g} energy"))
    if not rows:
        return ()
    if spec.energy_use:
        rows.append(("energy", f"{spec.energy_use:g} energy required"))
    if upkeep := building_maintenance(spec.id, game.bonuses_for("player")):
        rows.append(("credits", f"{upkeep:g} CR upkeep / turn"))
    return rows if len(rows) <= 3 else ()
