"""Owner-aware strategic controls shared by both local seats."""
from collections import Counter

import pygame as pg

from . import black_holes, boarding, combat, encounters, exploration, hotseat, hotseat_view, hyperlanes, monsters, outposts
from .empires import empire_color
from .galaxy_background import draw_galaxy_background
from .galaxy_star_art import draw_atlas_star
from .habitat_modules import display_name
from .model import RuleError
from .planet_art import draw_planet
from .production import BUILDINGS, SHIP_TYPES
from .research import BRANCHES, TECHNOLOGIES, choices
from .ui import CYAN, GOLD, INK, MUTED, panel, paragraph, shorten, text


class Commands:
    def __init__(self, app):
        self.app, self.game = app, app.game
        self.owner = self.game.hotseat.active
        self.seat = self.game.hotseat.seat
        self.tab = "Galaxy"
        self.pages = {}
        self.world = None
        self.ships = set()
        self.fleet_system = None
        self.choosing_course = False
        self.branch = next(iter(BRANCHES))
        self.catalog = "Buildings"
        self.feedback = ""

    def open(self, tab):
        self.tab = tab
        if tab == "Fleets":
            self.fleet_system = None
        self.choosing_course = False
        self.feedback = ""

    def action(self, operation, *args, **kwargs):
        if self.app.local_commands is not self:
            return False
        try:
            hotseat.require_seat(self.game, self.owner)
            operation(*args, **kwargs)
        except RuleError as error:
            self.app.toast(str(error), True)
            return False
        self.app.notice_error = False
        if self.game.result:
            hotseat_view.cover(self.app)
            self.app.save_game(autosave=True)
        return True

    def draw(self):
        app, game = self.app, self.game
        app.chrome("LOCAL HOT SEAT")
        text(app.canvas, game.empire_name_for(self.owner), (400, 30), 26, INK, "title")
        income, research = game.empire_rates_for(self.owner)
        text(app.canvas, f"Year {game.year}  ·  Turn {game.turn}     "
             f"{game.treasury_for(self.owner)} CR ({income:+})     "
             f"{game.resources_for(self.owner)} RES     {game.research_for(self.owner)} RP ({research:+})",
             (402, 72), 15, CYAN, "mono")
        tabs = ("Galaxy", "Fleets", "Colonies", "Research", "Turn reports")
        for i, label in enumerate(tabs):
            selected = self.tab == label or (self.tab in ("World", "System actions") and label == "Galaxy")
            app.button("hs_tab_"+label, label, (64+i*264, 124, 252, 51), lambda tab=label: self.open(tab),
                       "tab_active" if selected else "tab")
        if self.tab == "Galaxy":
            self.draw_map()
        elif self.tab == "System actions":
            self.draw_system_actions()
        elif self.tab == "World":
            self.draw_world()
        elif self.tab == "Fleets":
            self.draw_fleets()
        elif self.tab == "Colonies":
            self.draw_colonies()
        elif self.tab == "Research":
            self.draw_research()
        else:
            self.draw_reports()
        if self.feedback:
            text(app.canvas, shorten(self.feedback, 806, 17), (66, 785), 17, CYAN)
        app.button("hs_save", "Save game", (64, 826, 190, 50), app.save_game, shortcut="F5")
        app.button("hs_lock", "Cover screen", (267, 826, 205, 50), lambda: hotseat_view.cover(app))
        app.button("hs_end", "End turn", (1075, 815, 300, 64), lambda: hotseat_view.finish(app),
                   "command_primary", icon="turn", shortcut="E")

    def page(self, key, items, count, x, y):
        pages = max(1, (len(items)+count-1)//count)
        index = min(self.pages.get(key, 0), pages-1)
        if pages > 1:
            for n, delta in enumerate((-1, 1)):
                self.app.button(f"hs_page_{key}_{n}", "‹" if delta < 0 else "›",
                                (x+n*111, y, 42, 34),
                                lambda i=index+delta: self.pages.update({key: i}),
                                enabled=0 <= index+delta < pages)
            text(self.app.canvas, f"{index+1}/{pages}", (x+51, y+7), 13, MUTED)
        return items[index*count:(index+1)*count]

    def select_system(self, sid):
        if self.choosing_course:
            selected = [s for s in self.game.ships_owned_by(self.owner) if s.id in self.ships]
            if not selected:
                return
            risk = black_holes.risk(self.game, sid, self.owner)
            duration = self.game.travel_turns(self.game.systems[selected[0].system_id], self.game.systems[sid],
                                              self.owner, ships=selected)
            target = self.game.system_name(sid, self.owner)
            self.app.confirm("Set fleet course?", risk or f"{len(selected)} ships to {target} · {duration} turns.",
                             "Send fleet", lambda: self.send(sid, bool(risk)))
            return
        self.seat.system = sid
        self.pages["worlds"] = 0

    def send(self, sid, accept_risk):
        if self.action(self.game.send_ships, sorted(self.ships), sid, owner=self.owner,
                       accept_black_hole_risk=accept_risk):
            self.choosing_course = False
            self.feedback = f"Departure ordered for {self.game.system_name(sid, self.owner)}."
            self.ships.clear()

    def draw_map(self):
        app, game, owner = self.app, self.game, self.owner
        chart = pg.Rect(64, 202, 850, 554)
        draw_galaxy_background(app.canvas, chart, app.settings["galaxy_background"])
        fleets = Counter(s.system_id for s in game.visible_ships(owner) if not s.in_transit)
        observed = exploration.observed_systems(game, owner)
        surveys = {row.system_id: row for row in game.exploration.surveys if row.owner == owner}
        for star in black_holes.chart_systems(game, owner):
            x = chart.x + 29 + round(star.x*(chart.w-58))
            y = chart.y + 33 + round(star.y*(chart.h-68))
            survey = surveys.get(star.id)
            known = star.id in observed or survey is not None
            selected = star.id == self.seat.system
            # A distant colony uses only its last survey. Map markers need the
            # owner IDs, not freshly reconstructed Planet objects each frame.
            if star.id in observed:
                owners = (planet.owner for planet in star.worlds)
            elif survey:
                owners = (planet["owner"] for planet in survey.worlds)
            else:
                owners = ()
            colors = tuple(empire_color(who) for who in dict.fromkeys(owners) if who)
            shade = (255, 215, 154) if known else (119, 152, 172)
            app.button("hs_star_"+str(star.id), "", (x-12, y-12, 24, 24),
                       lambda s=star.id: self.select_system(s), "hotspot")
            draw_atlas_star(app.canvas, (x, y), shade, known, colors, GOLD if selected else None,
                            time=app.time, star_id=star.id, animated=app.settings["animated_background"])
            if known or selected:
                text(app.canvas, shorten(game.system_name(star.id, owner), 94, 12),
                     (min(x+11, chart.right-98), y+5), 12, INK if known else MUTED)
            if fleets[star.id]:
                pg.draw.circle(app.canvas, CYAN, (x, y+13), 3)
        panel(app.canvas, (930, 202, 446, 554))
        sid = self.seat.system
        system = game.known_system(sid, owner)
        text(app.canvas, game.system_name(sid, owner), (950, 224), 29, INK, "title")
        if self.choosing_course:
            paragraph(app.canvas, "Select a star on the map for the fleet's destination.", (950, 295), 390, 19, CYAN, 30)
            app.button("hs_cancel_route", "Cancel course selection", (951, 402, 401, 55),
                       lambda: self.open("Fleets"))
            return
        if system is None:
            text(app.canvas, "Unsurveyed system", (952, 287), 18, MUTED)
            return
        visible = game.system_visible(sid, owner)
        text(app.canvas, system.kind if visible else "Last surveyed", (952, 273), 16, MUTED)
        worlds = list(system.worlds)
        if visible:
            worlds.extend(s.habitat for s in game.visible_ships(owner)
                          if s.habitat and not s.in_transit and s.system_id == sid)
        for i, world in enumerate(self.page("worlds", worlds, 5, 1196, 683)):
            y = 316+i*62
            app.button(f"hs_world_{world.id}", "", (950, y, 402, 54),
                       lambda p=world.id: self.select_world(sid, p))
            if not world.habitat:
                draw_planet(app.canvas, world, (980, y+27), 38, game.seed+sid)
            text(app.canvas, shorten(world.name, 250, 18), (1011, y+13), 18, INK)
            if world.owner == owner:
                text(app.canvas, "Yours", (1340, y+17), 13, CYAN, right=True)
        if visible:
            own_fleet = game.fleet_at(sid, owner)
            app.button("hs_local_fleet", f"Fleet orders ({len(own_fleet)})", (950, 634, 197, 41),
                       lambda: self.open_local_fleet(sid), enabled=bool(own_fleet))
            app.button("hs_system_ops", "System actions", (1155, 634, 197, 41),
                       lambda: self.open("System actions"))

    def select_world(self, sid, pid):
        self.world = (sid, pid)
        self.open("World")

    def draw_world(self):
        app, game, owner = self.app, self.game, self.owner
        sid, pid = self.world
        known = game.known_system(sid, owner)
        if not known:
            self.open("Galaxy")
            return
        if pid < 0:
            world = next((s.habitat for s in game.visible_ships(owner)
                          if s.id == -pid and s.system_id == sid and not s.in_transit and s.habitat), None)
        else:
            world = known.worlds[pid]
        if world is None:
            self.open("Galaxy")
            return
        panel(app.canvas, (64, 202, 1312, 550))
        text(app.canvas, world.name, (106, 247), 41, INK, "title")
        text(app.canvas, f"{world.biome}  ·  {world.size}  ·  {world.richness}", (108, 316), 20, MUTED)
        text(app.canvas, game.empire_name_for(world.owner), (108, 361), 19, GOLD)
        if not world.habitat:
            draw_planet(app.canvas, world, (364, 550), 202, game.seed+sid)
        app.button("hs_map_back", "Back to map", (739, 654, 540, 52), lambda: self.open("Galaxy"))
        if not game.system_visible(sid, owner):
            text(app.canvas, "Last survey · Send a fleet for a current report.", (733, 276), 17, MUTED)
            return
        if world.owner == owner:
            app.button("hs_manage", "Manage colony", (739, 285, 540, 56), lambda: self.open("Colonies"))
            return
        rows = []
        if world.owner is None:
            ships = game.colony_ships_at(sid, owner=owner)
            if ships and not game.colonize_error(sid, pid, owner=owner):
                rows.append(("Settle planet", lambda: self.action(game.colonize, ships[0].id, sid, pid, owner=owner)))
            builders = outposts.ships_at(game, sid, owner)
            if builders and not outposts.deployment_error(game, sid, pid, owner):
                rows.append(("Build outpost", lambda: self.action(outposts.deploy, game, builders[0].id, sid, pid, owner)))
            if world.outpost_owner and not outposts.attack_error(game, sid, pid, owner):
                rows.append(("Attack outpost", lambda: self.action(outposts.attack, game, sid, pid, owner)))
        elif world.habitat:
            for mode in ("capture", "raid", "destroy"):
                if not boarding.error(game, -pid, mode, owner):
                    rows.append((mode.title()+" mothership", lambda m=mode: self.action(boarding.assault, game, -pid, m, owner)))
        else:
            if not game.bombardment_error(sid, pid, owner):
                rows.append(("Bombard", lambda: self.action(game.bombard, sid, pid, owner)))
            if not game.invasion_error(sid, pid, owner=owner):
                label = "Raid colony" if game._empire(owner).race_id == "varkesh" else "Land troops"
                rows.append((label, lambda: self.action(game.invade, sid, pid, owner=owner)))
        if not rows:
            paragraph(app.canvas, "Bring the appropriate ships into orbit to act here.", (740, 300), 460, 18, MUTED, 27)
        for i, (label, action) in enumerate(rows):
            app.button(f"hs_world_action_{i}", label, (739, 286+i*65, 540, 54), action)

    def draw_system_actions(self):
        app, game, owner, sid = self.app, self.game, self.owner, self.seat.system
        panel(app.canvas, (64, 202, 1312, 550))
        text(app.canvas, game.system_name(sid, owner), (96, 238), 33, INK, "title")
        rows = []
        if game.system_visible(sid, owner):
            if not encounters.search_error(game, sid, owner):
                rows.append(("Search with scout", lambda: self.order_search(sid)))
            if not hyperlanes.start_error(game, sid, owner):
                rows.append(("Research forgotten hyperlane", lambda: self.action(hyperlanes.start, game, sid, owner)))
            if not game.engagement_error(sid, owner):
                targets = ([None] if monsters.alive_at(game, sid) else
                           [who for who in game.opponents_at(sid, owner) if not game.engagement_error(sid, owner, who)])
                for who in targets:
                    label = game.empire_name_for(who) if who else "system guardian"
                    rows.append(("Engage "+label, lambda t=who: self.confirm_battle(sid, t)))
            for enemy in encounters.known_at(game, sid, owner):
                if not encounters.engagement_error(game, enemy.id, owner):
                    rows.append(("Engage "+enemy.name, lambda e=enemy.id: self.confirm_battle(sid, None, e)))
        for i, (label, action) in enumerate(self.page("ops", rows, 5, 1120, 661)):
            app.button(f"hs_system_action_{i}", label, (96, 328+i*59, 780, 51), action)
        if not rows:
            text(app.canvas, "No fleet actions available here.", (96, 333), 19, MUTED)
        app.button("hs_ops_back", "Back to map", (96, 664, 290, 49), lambda: self.open("Galaxy"))

    def order_search(self, sid):
        if self.action(encounters.start_search, self.game, sid, self.owner):
            self.feedback = "Scout search started."

    def confirm_battle(self, sid, target, pirate=None):
        def engage():
            if pirate is None:
                self.game.start_combat(sid, owner=self.owner, target=target)
            else:
                combat.begin_pirate_combat(self.game, pirate, self.owner)
            combat.resolve_automatically(self.game)
            self.feedback = self.seat.history[-1] if self.seat.history else "Battle resolved."
        self.app.confirm("Engage fleet?", "Both fleets will fight automatically. Ship losses are permanent.",
                         "Engage", lambda: self.action(engage))

    def open_local_fleet(self, sid):
        self.open("Fleets")
        self.fleet_system = sid
        self.ships.clear()
        self.pages["fleets"] = 0

    def toggle_ship(self, ship):
        if ship.id in self.ships:
            self.ships.remove(ship.id)
        else:
            if any(s.system_id != ship.system_id for s in self.game.ships_owned_by(self.owner) if s.id in self.ships):
                self.ships.clear()
            self.ships.add(ship.id)
        self.feedback = ""

    def plot(self):
        self.seat.system = self.game.ship_at(min(self.ships), owner=self.owner).system_id
        self.open("Galaxy")
        self.choosing_course = True

    def draw_fleets(self):
        app, game, owner = self.app, self.game, self.owner
        panel(app.canvas, (64, 202, 1312, 550))
        title = "Your ships"
        fleet = game.ships_owned_by(owner)
        if self.fleet_system is not None:
            title = f"Fleet at {game.system_name(self.fleet_system, owner)}"
            fleet = game.fleet_at(self.fleet_system, owner)
            app.button("hs_all_fleets", "All ships", (946, 223, 208, 43), lambda: self.open("Fleets"))
        text(app.canvas, title, (92, 224), 29, INK, "title")
        self.ships.intersection_update(s.id for s in fleet if not s.in_transit)
        for i, ship in enumerate(self.page("fleets", fleet, 8, 1200, 225)):
            location = game.system_name(ship.system_id, owner)
            route = (f"Ordered to {game.system_name(ship.destination, owner)}" if ship.departure_pending else
                     f"To {game.system_name(ship.destination, owner)} · {ship.turns_remaining} turns" if ship.has_course else "In orbit")
            app.button(f"hs_ship_{ship.id}", f"{ship.name}     ·     {location}     ·     {route}",
                       (92, 284+i*47, 1255, 42), lambda s=ship: self.toggle_ship(s),
                       "tab_active" if ship.id in self.ships else "tab", enabled=not ship.in_transit)
        app.button("hs_plot", f"Plot course ({len(self.ships)})", (92, 680, 381, 50), self.plot,
                   "primary", enabled=bool(self.ships))
        pending = [s.id for s in fleet if s.id in self.ships and s.departure_pending]
        app.button("hs_cancel_departure", "Cancel departure", (489, 680, 329, 50),
                   lambda: self.action(game.cancel_departures, pending, owner=owner), enabled=bool(pending))

    def draw_colonies(self):
        app, game, owner = self.app, self.game, self.owner
        worlds = game.settlements(owner)
        locations = {(s.id, p.id): p for s, p in worlds}
        if self.world not in locations:
            self.world = next(iter(locations), None)
        panel(app.canvas, (64, 202, 350, 556))
        text(app.canvas, "Your colonies", (82, 227), 25, INK, "title")
        for i, (system, planet) in enumerate(self.page("colonies", worlds, 6, 233, 695)):
            loc = (system.id, planet.id)
            app.button(f"hs_colony_{loc[0]}_{loc[1]}", planet.name, (80, 293+i*60, 315, 53),
                       lambda where=loc: self.choose_colony(where),
                       "tab_active" if self.world == loc else "tab")
        if self.world is None:
            return
        sid, pid = self.world
        planet = locations[self.world]
        panel(app.canvas, (430, 202, 946, 556))
        text(app.canvas, planet.name, (450, 225), 29, INK, "title")
        text(app.canvas, f"{planet.population} B inhabitants · {planet.workers} in industry",
             (452, 271), 17, MUTED)
        for i, role in enumerate(("farmers", "scientists", "miners")):
            x = 452+i*295
            text(app.canvas, f"{role.title()}  {getattr(planet, role)}", (x, 310), 16, INK)
            for k, (src, dst) in enumerate(((role, "workers"), ("workers", role))):
                app.button(f"hs_job_{role}_{k}", "−" if k == 0 else "+", (x+143+k*45, 300, 41, 39),
                           lambda a=src, b=dst: self.action(game.move_worker, sid, pid, a, b, owner=owner),
                           enabled=getattr(planet, src) > 0)
        for i, name in enumerate(("Buildings", "Ships", "Queue")):
            app.button("hs_catalog_"+name, name, (451+i*218, 361, 208, 42),
                       lambda tab=name: setattr(self, "catalog", tab), "tab_active" if self.catalog == name else "tab")
        app.button("hs_trade", "Trade goods", (1108, 361, 246, 42),
                   lambda: self.action(game.set_trade_goods, sid, pid, owner=owner),
                   "tab_active" if planet.trade_goods else "tab")
        if self.catalog == "Queue":
            queue = list(enumerate(planet.construction_queue))
            if not queue:
                text(app.canvas, "Production queue is empty.", (455, 444), 17, MUTED)
            for i, (index, item) in enumerate(self.page("queue", queue, 4, 1196, 705)):
                y = 425+i*59
                name = display_name(item.spec, planet.habitat)
                text(app.canvas, f"{index+1}. {name}", (454, y+7), 18, INK)
                app.button(f"hs_prioritize_{index}", "Build first", (935, y, 184, 45),
                           lambda j=index: self.action(game.prioritize_construction, sid, pid, j, owner=owner),
                           enabled=index > 0 or planet.trade_goods)
                app.button(f"hs_remove_{index}", "Remove", (1132, y, 222, 45),
                           lambda j=index: self.action(game.cancel_construction, sid, pid, j, owner=owner))
        else:
            catalogue = BUILDINGS if self.catalog == "Buildings" else SHIP_TYPES
            available = [identifier for identifier in catalogue if not game.project_error(sid, pid, identifier, owner=owner)]
            if not available:
                text(app.canvas, "No projects available in this category.", (454, 451), 18, MUTED)
            for i, identifier in enumerate(self.page(self.catalog, available, 6, 1196, 705)):
                spec = game.project_spec(identifier, owner)
                label = f"{display_name(spec, planet.habitat)} · {game.project_price(identifier, owner)} RES"
                app.button(f"hs_build_{identifier}", label, (451+(i%2)*452, 429+(i//2)*65, 441, 56),
                           lambda item=identifier: self.queue(sid, pid, item))
        current = ("Trade goods" if planet.trade_goods else
                   display_name(planet.construction_queue[0].spec, planet.habitat) if planet.construction_queue else "Idle")
        text(app.canvas, shorten(f"Producing: {current}   ·   {len(planet.construction_queue)} queued", 697, 16),
             (453, 702), 16, CYAN)

    def choose_colony(self, where):
        self.world = where
        self.pages.clear()
        self.feedback = ""

    def queue(self, sid, pid, item):
        if self.action(self.game.queue_project, sid, pid, item, owner=self.owner):
            planet = self.game.planet_at(sid, pid)
            self.feedback = f"Queued {display_name(self.game.project_spec(item, self.owner), planet.habitat)} on {planet.name}."

    def draw_research(self):
        app, game = self.app, self.game
        state = game.research_state(self.owner)
        panel(app.canvas, (64, 202, 393, 555))
        panel(app.canvas, (472, 202, 904, 555))
        text(app.canvas, "Research fields", (87, 231), 26, INK, "title")
        branches = list(state.required_branches)
        if self.branch not in branches:
            self.branch = branches[0]
        for i, branch in enumerate(self.page("branches", branches, 7, 265, 706)):
            app.button("hs_branch_"+branch, BRANCHES[branch].name, (86, 294+i*55, 347, 47),
                       lambda b=branch: setattr(self, "branch", b), "tab_active" if branch == self.branch else "tab")
        tier = state.next_tier(self.branch)
        text(app.canvas, BRANCHES[self.branch].name, (497, 234), 29, INK, "title")
        text(app.canvas, f"Tier {tier}  ·  Select a research project", (499, 289), 17, MUTED)
        for i, tech in enumerate(choices(self.branch, tier)):
            y = 344+i*102
            active = state.active == tech.id
            label = tech.name + (" · In progress" if active else f" · {tech.cost} RP")
            self.app.button("hs_tech_"+tech.id, label, (498, y, 847, 52),
                            lambda t=tech.id: self.action(game.choose_research, t, owner=self.owner),
                            "tab_active" if active else "tab", enabled=not game.research_error(tech.id, owner=self.owner))
            text(app.canvas, shorten(tech.description, 833, 15), (507, y+62), 15, MUTED)
        caption = (f"{TECHNOLOGIES[state.active].name} · {state.progress}/{TECHNOLOGIES[state.active].cost} RP"
                   if state.active else "No active research project")
        text(app.canvas, shorten(caption, 820, 18), (498, 707), 18, CYAN)

    def draw_reports(self):
        app = self.app
        panel(app.canvas, (64, 202, 1312, 555))
        text(app.canvas, "Turn reports", (93, 231), 31, INK, "title")
        log = list(reversed(self.seat.history))
        if not log:
            text(app.canvas, "Your first report arrives after the galaxy advances.", (94, 321), 18, MUTED)
        for i, line in enumerate(self.page("reports", log, 9, 1196, 229)):
            text(app.canvas, shorten(line, 1245, 18), (95, 308+i*46), 18, INK)
