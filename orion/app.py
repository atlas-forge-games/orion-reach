"""Screen controller and event loop. Gameplay rules live in model.py."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from math import ceil, dist
from pathlib import Path
import pygame as pg

from .art import Backdrop, SIZE
from .window_layout import interface_scale, reference_layout, view_profile
from .audio import Audio
from .branding import SPLASH_SECONDS, STUDIO_NAME, StudioBrand, draw_game_brand
from . import GAME_TITLE, __version__
from . import hotseat_view, cinematic_events
from .title_screen import draw_menu
from .model import GALAXY_SIZES, PLAYER, RIVAL, RuleError, SaveError, new_game
from .buildings import BUILDINGS
from .habitat_modules import display_name
from .storage import Storage
from .system_views import STAR_COLORS, draw_system
from .megastructure_view import draw_megastructure
from .hyperlane_view import draw_hyperlane
from .encounter_view import draw_encounters
from .hyperlane_art import draw_network
from . import hyperlanes
from .frame_cache import frame_queries
from .planet_view import draw_planet_overview, draw_production, production_ship_detail, worker_area_right, worker_row_rect, worker_selection_count
from .colony_view import draw_colony, turn_label
from .empire import FILTERS, SORT_KEYS, colony_rows
from .empire_scroll import ColonyScroll, row_key, handle_input as handle_empire_input
from .empire_view import draw_empire
from .rival_view import draw_rival
from .diplomacy_view import draw_diplomacy
from .statistics_view import draw_statistics
from .specialist_view import draw_specialists
from . import specialists as specialist_rules
from .statistics import METRICS as STATISTIC_METRICS
from .contact_view import draw_contact
from .council_view import draw_council
from . import envoy, first_contact
from .personalities import personality
from .research_view import draw_research, draw_technology_info
from .research import BRANCHES, TECHNOLOGIES, branch_tiers
from .combat import retreat_destination
from .combat_view import draw_combat
from . import combat_camera
from .combat_effects import CombatAnimation
from . import combat_geometry as geometry
from .victory import CONDITIONS, colonies
from .victory_view import draw_objectives, draw_result
from .ground_view import draw_ground
from . import ground_replay
from .news_view import NEWS_PER_PAGE, draw_news
from . import news as news_rules
from . import defenses, monsters, sensors, black_holes, black_hole_view
from .sensor_view import draw_coverage, draw_contacts, draw_contact_panel
from .production import PROJECTS, SHIP_TYPES
from .designs import loadout_error
from .designer_view import draft, draw_designer
from .designer_info import draw_designer_info
from .setup_view import draw_race_select, draw_setup
from .settings_view import SECTIONS as SETTINGS_SECTIONS, draw_settings
from .races import SETUP_RACES as RACES
from .observer_view import draw_observer, draw_observer_header
from .empires import PLAYER_PALETTES, empire_color, max_rivals
from . import diplomacy as diplomacy_balance
from .fleet_views import FLEETS_PER_PAGE, QUEUE_PER_PAGE, draw_fleets, draw_shipyard
from .fleets import fleet_containing
from .galaxy_fleet_view import FLEET_SHIPS_PER_PAGE, PICKER_SHIPS_PER_PAGE, draw_fleet, draw_fleet_popup, draw_fuel_range, draw_map_fleets, draw_map_guardians, draw_order_panel, guardian_markers, draw_map_pirates, pirate_markers, star_label_rects, ordered_ships
from .galaxy_system_view import PLANETS_PER_PAGE, draw_system_panel, system_entries, entry_key
from .motherships import visible_at
from . import campaign_ui
from .galaxy_layout import DEFAULT_LAYOUT, GalaxyLayout
from .galaxy_hud import draw_galaxy_header, draw_galaxy_commands, draw_resource_popup
from .galaxy_background import draw_galaxy_background
from . import system_zoom
from .galaxy_camera import GalaxyCamera, clear_gesture, draw_map_navigation, handle_map_input, update_map_input
from .galaxy_labels import draw_system_label, known_owners
from .galaxy_star_art import draw_atlas_star, star_hit_radius
from .galaxy_style import STYLES as GALAXY_STYLES, clean_map, map_style
from .galaxy_fleet_view import draw_clean_fleet_routes, draw_fleet_exhaust, fleet_cruise_speed
from .encyclopedia import CATEGORIES, category_articles
from .encyclopedia_view import ARTICLES_PER_PAGE, INDEX_RECT, article_body_rect, draw_info, scroll_article, selected_article
from .exploration import known_rival_colonies
from .exploration_view import FINDS_PER_PAGE, draw_exploration, draw_system_intelligence
from .ui import (Button, CYAN, FAINT, GOLD, INK, LINE, MUTED, PANEL, RED, RIVAL_COLOR,
                 arrow, emblem, font, panel, paragraph, shorten, text, text_image, wrapped_lines)
from .display import Canvas, DisplayView, UI_SCALES
from .campaign_navigation import GAME_SCREENS

MAP = DEFAULT_LAYOUT.chart  # Reference size for offline previews.
TURN_INPUT_EVENTS=(pg.KEYDOWN,pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP,pg.MOUSEWHEEL,pg.TEXTINPUT)


class App:
    def __init__(self,data_dir: Path | None=None,capture=False,skip_intro=False):
        pg.display.init()
        pg.font.init()
        # App can be re-created in an interpreter after pygame.quit().
        font.cache_clear()
        text_image.cache_clear()
        self.storage=Storage(data_dir)
        self.settings=self.storage.load_settings()
        self.capture=capture
        self.windowed_size=(1280,800)
        self.window=pg.display.set_mode(self.windowed_size,pg.RESIZABLE)
        pg.display.set_caption(f"{GAME_TITLE} | Space Strategy Prototype")
        self.display_view=DisplayView()
        self.canvas=Canvas(SIZE)
        self.page_view=self.display_view
        self.page_canvas=self.canvas
        self.dialog_view=DisplayView()
        self.dialog_canvas=None
        self.displayed_dialog=None
        self.campaign_page=None
        self.inspected_ship_id=None
        self.empire_layout=None
        self.empire_scroll=ColonyScroll()
        self.viewport=pg.Rect(0,0,*self.windowed_size)
        self.backdrop=Backdrop()
        self.brand=StudioBrand()
        self.title_art=None
        self.menu_reveal=None
        self.system_zoom=None
        self.orbit_inspection=None
        self.presented_page=None
        self.clock=pg.time.Clock()
        self.running=True
        self.screen="menu" if capture or skip_intro else "splash"
        self.game=None
        self.local_setup=None
        self.turn_busy=False
        self.turn_generation=0
        self.buttons=[]
        self.technology_regions=[]
        self.module_regions=[]
        self.production_cards={}
        self.last_production_click=None
        self.production_info_regions=[]
        self.focus=None
        self.menu_focus=None
        self.keyboard_mode=False
        self.mouse=(-1,-1)
        self.pressed=None
        self.time=0.0
        self.colony_traffic_start=0.0
        self.weather_cue=None
        self.splash_started=0.0
        self.dialog=None
        self.contact_owner=None
        self.contact_return="galaxy"
        self.contact_replay=False
        self.transmission=None
        self.notice=""
        self.notice_until=0.0
        self.notice_error=False
        self.saved_until=0.0
        self.empire="Terran Union"
        self.seed=""
        self.size="Standard"
        self.race_id="terran"
        self.rival_count=1
        self.observer_tab="empires"
        self.observer_page=0
        self.rival_id=RIVAL
        self.fog_of_war=True
        self.victory_conditions=CONDITIONS
        self.with_encounters=True
        self.field=None
        self.select_all=False
        self.settings_return="menu"
        self.settings_section=None
        self.pause_return="galaxy"
        self.campaign_view="galaxy"
        self.info_return="galaxy"
        self.info_focus=None
        self.info_category="basics"
        self.info_article="welcome"
        self.info_page=0
        self.info_scroll=0
        self.colony_slot=None
        self.colony_build_page=0
        self.colony_catalog_page=0
        self.surface_build_request=None
        self.surface_build_preview=None
        self.surface_ground_down=None
        self.surface_scene_rect=None
        self.clear_worker_selection()
        self.production_page=0
        self.catalog_page=0
        self.ship_catalog_page=0
        self.designer_return="fleets"
        self.design_campaign=None
        self.design_location=(0,2)
        self.design_page=0
        self.new_design()
        self.reset_empire_view()
        self.reset_fleet_view()
        self.reset_combat_view()
        self.reset_ground_view()
        self.load_rows=[]
        self.load_page=0
        self.audio=Audio(enabled=not capture)
        if self.screen!="splash":
            self.audio.apply_music(self.settings["music"],self.settings["music_volume"])
        if self.settings["fullscreen"] and not capture:
            self.set_fullscreen(True)
        self.render()

    def toast(self,message,error=False):
        # Routine confirmations are already visible in the affected controls.
        # Keep this shared policy for campaign screens and the combat simulator.
        if not error:
            return
        self.notice=str(message)
        self.notice_until=self.time+7
        self.notice_error=True
        self.saved_until=0.0

    def show_saved(self):
        self.notice=""
        self.notice_until=0.0
        self.notice_error=False
        self.saved_until=self.time+3

    def go(self,screen, *, idle_prompt=False):
        if screen == "menu":
            self.local_setup = None
        if self.game and self.game.hotseat:
            if screen == "menu":
                hotseat_view.lock(self)
            elif self.game.hotseat.waiting and screen in (*GAME_SCREENS, "pause"):
                screen = "hotseat_handoff"
            elif screen in GAME_SCREENS and self.game.combat is not None:
                from .combat import resolve_automatically
                resolve_automatically(self.game)
                screen = "system"
        clear_gesture(self)
        self.surface_build_request=None
        self.surface_build_preview=None
        self.surface_ground_down=None
        if screen in GAME_SCREENS and self.game is None:
            screen="menu"
        if self.game and self.game.is_observer:
            tabs={"empire":"empires", "diplomacy":"diplomacy", "research":"research", "fleets":"fleets",
                  "objectives":"objectives", "designer":"fleets", "exploration":"empires", "specialists":"empires"}
            if screen in tabs:
                self.observer_tab=tabs[screen]
                self.observer_page=0
                screen="observer"
        if self.game and self.ground_reports and screen in GAME_SCREENS and screen!="contact":
            screen="ground"
        elif self.game and self.game.result is not None and screen in GAME_SCREENS and screen not in ("news","contact"):
            screen="result"
        elif self.game and self.game.combat is not None and screen in GAME_SCREENS and screen!="contact":
            screen="combat"
        elif self.game and self.game.council.pending and screen in GAME_SCREENS:
            screen="council"
        elif screen in ("combat","result"):
            screen="galaxy"
        if screen=="ground" and not self.ground_reports and self.ground_target is None:
            screen="galaxy"
        if screen in ("planet","colony","shipyard","production") and self.game.selected_planet is None:
            screen="system"
        if screen in ("planet","colony","shipyard","production") and not self.selected_habitat() and not self.game.system_explored(self.game.selected_system):
            screen="system"
        if screen in ("colony","shipyard","production") and not self.selected_habitat() and not self.game.system_visible(self.game.selected_system):
            screen="planet"
        if screen=="production" and self.game.planet_at(self.game.selected_system,self.game.selected_planet).owner!=PLAYER:
            screen="planet"
        colony_screens=("planet","colony","shipyard","production")
        # Keep the old location: planet/system navigation can change selection
        # before go() runs. Reading Info, pausing, or choosing research is temporary.
        location=(self.game.campaign_id,self.game.selected_system,self.game.selected_planet) if self.game else None
        temporary=(screen not in GAME_SCREENS or screen in
                   ("research","designer","exploration","empire","diplomacy","statistics","specialists","fleets","fleet","rival","objectives",
                    "contact","news","ground","combat","council","result","encounters"))
        if self.colony_visit and not temporary:
            leaving=(screen not in colony_screens or self.colony_visit!=location)
            closing_builder=self.screen in ("production","colony","shipyard") and screen=="planet" and not idle_prompt
            if leaving or closing_builder:
                self.default_idle_production(self.colony_visit)
            if leaving:
                self.idle_colony_review=None
                self.colony_visit=None
        if screen in colony_screens:
            if self.colony_visit != location:
                self.colony_traffic_start=self.time
            self.colony_visit=location
        if screen not in ("galaxy","pause","settings"):
            self.route_ship_id=None
            self.map_order_ids=()
            self.fleet_popup=False
        self.orbit_inspection=None
        self.cancel_system_zoom()
        self.system_zoom=system_zoom.begin(self,screen)
        self.presented_page=None
        if screen=="contact":
            envoy.connect(self,self.contact_owner,"archive" if self.contact_replay else "greeting")
        elif screen not in ("pause","settings","info") and not (
                self.screen in ("pause","info") and screen=="diplomacy" and envoy.live(self)):
            envoy.disconnect(self)
        self.screen=screen
        self.resource_hover=self.resource_popup=None
        self.last_production_click=None
        self.production_cards.clear()
        self.clear_worker_selection()
        self.buttons=[]
        self.technology_regions=[]
        self.focus=None
        self.pressed=None
        self.field=None
        self.select_all=False
        pg.key.stop_text_input()
        if screen in GAME_SCREENS and screen!="contact":
            self.campaign_view=screen
        if screen=="contact":
            self.focus="contact_continue"
        if screen=="galaxy":
            self.focus=f"star_{self.game.selected_system}"
            if self.map_view_system!=self.game.selected_system:
                self.ensure_map_system(self.game.selected_system)
        if screen=="race_select":
            self.focus=f"race_{self.race_id}"
        if screen=="setup":
            self.focus="empire"
        if screen=="colony":
            self.focus="build_factory"
        if screen=="shipyard":
            self.focus="build_colony_ship"
        if screen=="fleets":
            self.change_fleet_page(0)
        if screen=="fleet":
            self.change_manifest_page(0)
        if screen=="exploration":
            self.focus="exploration_back"
        if screen=="news":
            news_rules.mark_read(self.game)
            self.focus="news_back" if self.game.result else "galaxy_map"
        if screen=="empire":
            self.focus_empire_row()
        if screen=="rival":
            self.focus="rival_back" if self.game.opponent else "add_rival"
        if screen=="diplomacy":
            self.focus="audience_contacts" if envoy.live(self) else "diplomacy_back"
        if screen=="statistics":
            self.focus="statistics_back"
        if screen=="specialists":
            self.focus="specialists_back"
        if screen=="research":
            self.focus=f"research_branch_{self.research_branch}"
        if screen=="objectives":
            self.focus="objectives_back"
        if screen=="result":
            self.focus="result_menu"
        if screen=="council":
            election=self.game.council.election
            self.focus="council_abstain" if election and election.status=="voting" else "council_accept" if self.game.council.pending else "galaxy_map"
        if screen=="ground":
            ground_replay.enter(self)
            self.focus="ground_continue" if self.ground_reports else "ground_launch"
        if screen=="combat":
            self.sync_combat_selection()
            self.combat_ai_due=self.time+.8
            self.combat_last_update=self.time
            self.focus="combat_continue" if self.game.combat.status!="active" else "combat_auto" if self.combat_auto else "combat_end_turn"
        if screen=="system":
            known=self.game.known_system(self.game.selected_system)
            worlds=known.worlds if known else []
            self.focus="galaxy_map"
            self.preview_world=None
            if worlds:
                first=next((p.id for p in worlds if p.colonized),0)
                chosen=self.game.selected_planet if self.game.selected_planet is not None else first
                self.focus=f"world_{chosen}"
        if screen=="load":
            self.load_rows=self.storage.list_saves()
            self.load_page=0
        if screen=="splash":
            self.splash_started=self.time
        self.prompt_idle_research()
        if not idle_prompt:
            self.prompt_idle_colony()

    def default_idle_production(self, location):
        if not self.game or not location or location[0]!=self.game.campaign_id or self.game.strategy_error(PLAYER):
            return False
        _,sid,pid=location
        if pid is None or (pid < 0 and not any(s.habitat and s.habitat.id == pid for s in self.game.ships)):
            return False
        planet=self.game.planet_at(sid,pid)
        if planet.owner!=PLAYER or not planet.production_idle:
            return False
        self.game.set_trade_goods(sid,pid)
        self.save_game(autosave=True)
        return True

    def collect_idle_colonies(self):
        self.idle_colonies=[(s.id,p.id) for s,p in self.game.settlements(PLAYER) if p.production_idle] if not self.game.is_observer else []

    def prompt_idle_colony(self, *, force=False):
        safe=("galaxy","system","empire","fleets","fleet")
        if self.idle_colony_review is None or force:
            safe+=("planet","production","colony","shipyard")
        if force:
            safe+=("diplomacy","statistics","objectives","exploration","rival")
        if (not self.game or not self.idle_colonies or self.screen not in safe
                or self.dialog or self.ground_reports or self.game.strategy_error(PLAYER)
                or first_contact.pending(self.game)):
            return False
        while self.idle_colonies:
            sid,pid=self.idle_colonies.pop(0)
            if pid < 0 and not any(s.habitat and s.habitat.id == pid for s in self.game.ships):
                continue
            planet=self.game.planet_at(sid,pid)
            if planet.owner!=PLAYER or not planet.production_idle:
                continue
            self.game.selected_system,self.game.selected_planet=sid,pid
            self.planet_return="galaxy"
            self.colony_slot=None
            self.production_page=self.catalog_page=self.ship_catalog_page=0
            self.go("planet",idle_prompt=True)
            self.idle_colony_review=(self.game.campaign_id,sid,pid)
            self.toast(f"{planet.name} needs production · Choose a project or leave to produce Trade Goods")
            return True
        return False

    def update_splash(self):
        if (self.screen=="splash" and not self.dialog
                and self.time-self.splash_started>=SPLASH_SECONDS):
            self.go("menu")

    def open_system(self,system_id):
        if self.game is None or not 0 <= system_id < len(self.game.systems):
            return
        if not black_holes.charted(self.game,self.game.systems[system_id]):
            return
        if self.game.selected_system != system_id:
            self.game.selected_planet=None
        self.game.selected_system=system_id
        self.go("galaxy" if black_holes.at(self.game,system_id) else "system")

    def cancel_system_zoom(self):
        if self.system_zoom:
            self.system_zoom.stop()
            self.system_zoom=None

    def selected_habitat(self):
        if not self.game or self.game.selected_planet is None or self.game.selected_planet >= 0:
            return None
        return next((s for s in self.game.visible_ships() if s.habitat is not None
                     and s.habitat.id == self.game.selected_planet), None)

    def open_mothership(self, ship_id):
        ship = next((s for s in self.game.visible_ships() if s.id == ship_id and s.habitat is not None), None)
        if ship is None:
            return
        self.game.selected_system, self.game.selected_planet = ship.system_id, ship.habitat.id
        self.planet_return = "system" if self.screen == "system" else "galaxy"
        self.colony_slot = None
        self.shipyard_page = self.shipyard_catalog_page = 0
        self.go("planet")

    def open_planet(self,planet_id):
        if not self.game.system_explored(self.game.selected_system):
            self.go("system")
            return
        worlds=self.game.systems[self.game.selected_system].worlds
        if not 0 <= planet_id < len(worlds):
            return
        if self.screen in ("galaxy","system"):
            self.planet_return=self.screen
        self.game.selected_planet=planet_id
        self.colony_slot=None
        self.shipyard_page=0
        self.shipyard_catalog_page=0
        self.go("planet")

    def close_planet(self):
        self.go(self.planet_return)
        self.focus_galaxy_planet()

    def focus_galaxy_planet(self):
        if self.screen=="galaxy" and self.game.selected_planet is not None:
            known=self.game.known_system(self.game.selected_system)
            entries=system_entries(self.game,known) if known else []
            selected=next((i for i,p in enumerate(entries) if p.id==self.game.selected_planet),None)
            if selected is not None:
                self.galaxy_planet_page=selected//PLANETS_PER_PAGE
                self.focus=f"star_{self.game.selected_system}" if self.inspector_collapsed else entry_key(entries[selected])

    def change_galaxy_planet_page(self,delta):
        known=self.game.known_system(self.game.selected_system)
        entries=system_entries(self.game,known) if known else []
        if not entries:
            return
        last=(len(entries)-1)//PLANETS_PER_PAGE
        self.galaxy_planet_page=max(0,min(last,self.galaxy_planet_page+delta))
        self.focus=entry_key(entries[self.galaxy_planet_page*PLANETS_PER_PAGE])

    def reset_fleet_view(self):
        self.map_camera=GalaxyCamera()
        self.galaxy_layout=DEFAULT_LAYOUT
        self.solar_layout=None
        self.preview_world=None
        self.resource_hover=self.resource_popup=None
        self.inspector_collapsed=False
        self.map_drag=None
        self.map_pan_keys=set()
        self.map_view_system=None
        self.colony_visit=None
        self.idle_colonies=[]
        self.idle_colony_review=None
        self.planet_return="system"
        self.galaxy_planet_page=0
        self.galaxy_page_system=None
        self.fleet_page_system=None
        self.orbit_page=0
        self.system_mothership_page=0
        self.system_mothership_system=None
        self.hyperlane_system=None
        self.hyperlane_page=0
        self.encounter_system=None
        self.encounter_page=0
        self.fleet_return="galaxy"
        self.fleet_return_selection=(0,None)
        self.fleet_page=0
        self.shipyard_page=0
        self.shipyard_catalog_page=0
        self.route_ship_id=None
        self.fleet_anchor_id=None
        self.fleet_selected_ids=set()
        self.manifest_page=0
        self.map_order_ids=()
        self.fleet_popup=False
        self.fleet_popup_rect=None
        self.exploration_return="galaxy"
        self.exploration_return_selection=(0,None)
        self.exploration_page=0
        self.news_page=0
        self.show_sensors=False
        self.sensor_contact_id=None

    @property
    def map_rect(self):
        return self.galaxy_layout.chart

    @property
    def hud_layout(self):
        if self.campaign_page:
            return self.campaign_page.hud
        return self.solar_layout.hud if self.solar_layout else self.galaxy_layout

    def on_galaxy_chart(self,screen=None):
        screen=self.screen if screen is None else screen
        return screen=="galaxy" or (screen=="system" and self.game and
               self.game.systems[self.game.selected_system].kind==black_holes.KIND)

    def toggle_inspector(self):
        self.inspector_collapsed=not self.inspector_collapsed
        self.fleet_popup_rect=None
        self.focus="toggle_inspector"
        self.pressed=None

    def show_sensor_control(self):
        return (not self.game.is_observer and not self.fleet_popup and not self.map_order_ids
                and self.route_ship_id is None)

    def show_map_order_strip(self):
        # Individual courses use the strip's Send button. Fleet orders live in the inspector.
        return (self.route_ship_id is not None or
                (self.galaxy_layout.inspector is None and bool(self.fleet_popup or self.map_order_ids)))

    def map_overlays(self):
        layout=self.galaxy_layout
        regions=[layout.camera_tools,layout.panel_toggle]
        if self.show_sensor_control():
            regions.append(layout.sensors)
        if self.show_map_order_strip():
            regions.append(layout.order_strip)
        return regions

    def map_background_at(self,point):
        if self.resource_popup and self.resource_popup[1].collidepoint(point):
            return False
        return self.map_rect.collidepoint(point) and not any(r.collidepoint(point) for r in self.map_overlays())

    def inspector_has_pages(self):
        if self.fleet_popup:
            return len(self.viewed_fleet())>PICKER_SHIPS_PER_PAGE
        if self.sensor_contact_id is not None or self.route_ship_id is not None or self.map_order_ids:
            return False
        known=self.game.known_system(self.game.selected_system)
        return bool(known and len(system_entries(self.game,known))>PLANETS_PER_PAGE)

    def toggle_sensors(self):
        if self.game.is_observer:
            return
        self.show_sensors=not self.show_sensors
        if self.show_sensors and not sensors.centers(self.game):
            self.toast("Research Deep-space Radar to scan around your colonies.",True)

    def open_sensor_map(self,system_id):
        self.close_fleet_popup()
        self.route_ship_id=None
        self.game.selected_system=system_id
        self.game.selected_planet=None
        self.sensor_contact_id=None
        self.show_sensors=True
        self.go("galaxy")

    def open_sensor_contact(self,identifier):
        self.close_fleet_popup()
        self.route_ship_id=None
        self.inspector_collapsed=False
        self.sensor_contact_id=identifier
        self.focus="sensor_close"

    def close_sensor_contact(self):
        self.sensor_contact_id=None
        self.focus="sensor_overlay"

    def bombard_request(self):
        game=self.game
        sid,pid=game.selected_system,game.selected_planet
        reason=game.bombardment_error(sid,pid)
        if reason:
            self.toast(reason,True)
            return
        planet=game.planet_at(sid,pid)
        shield_loss,troop_loss=defenses.bombardment_forecast(game,sid,pid)
        def execute():
            try:
                report=game.bombard(sid,pid)
                self.save_game(autosave=True)
                self.toast(report.message)
            except RuleError as exc:
                self.toast(exc,True)
        self.confirm("Bombard "+planet.name+"?",
                     f"Expected losses: {shield_loss} shield points and {troop_loss} defending troops. "
                     f"The shield currently has {planet.shield_points} points and absorbs fire before troops take damage. "
                     "Civilian population is unaffected. Each armed ship can bombard once per turn. "
                     "This ends treaties and sets relations to -100.","Bombard defenses",execute)

    def viewed_fleet(self):
        return fleet_containing(self.game.visible_ships(),self.fleet_anchor_id)

    def manifest_page_size(self):
        return PICKER_SHIPS_PER_PAGE if self.fleet_popup else FLEET_SHIPS_PER_PAGE

    def sync_fleet_selection(self):
        ships=self.viewed_fleet()
        eligible={s.id for s in ships if s.owner==PLAYER and not s.in_transit}
        self.fleet_selected_ids.intersection_update(eligible)
        last=max(0,(len(ships)-1)//self.manifest_page_size())
        self.manifest_page=min(self.manifest_page,last)
        return ships

    def open_map_fleet(self,ship_id):
        self.sensor_contact_id=None
        ships=fleet_containing(self.game.visible_ships(),ship_id)
        if not ships:
            self.toast("That fleet is no longer available.",True)
            return
        self.inspector_collapsed=False
        self.fleet_anchor_id=ship_id
        self.fleet_selected_ids={s.id for s in ships if s.owner==PLAYER and not s.in_transit}
        self.manifest_page=0
        self.game.selected_system=ships[0].system_id
        self.game.selected_planet=None
        self.route_ship_id=None
        self.go("galaxy")
        self.fleet_popup=True
        self.map_order_ids=tuple(sorted(self.fleet_selected_ids))
        self.focus=f"fleet_select_{ships[0].id}" if self.fleet_selected_ids else "fleet_popup_close"

    def close_fleet_popup(self):
        # Closing a selector does not revoke a course that was already issued.
        self.fleet_popup=False
        self.fleet_popup_rect=None
        self.map_order_ids=()
        self.fleet_selected_ids.clear()
        self.focus=f"star_{self.game.selected_system}" if self.game else None

    def toggle_fleet_ship(self,ship_id):
        ships=self.sync_fleet_selection()
        if not any(s.id==ship_id and s.owner==PLAYER and not s.in_transit for s in ships):
            return
        if ship_id in self.fleet_selected_ids:
            self.fleet_selected_ids.remove(ship_id)
        else:
            self.fleet_selected_ids.add(ship_id)
        if self.fleet_popup:
            self.map_order_ids=tuple(sorted(self.fleet_selected_ids))
        self.focus=f"fleet_select_{ship_id}"

    def select_fleet_ships(self,all_ships=True):
        ships=self.sync_fleet_selection()
        self.fleet_selected_ids=({s.id for s in ships if s.owner==PLAYER and not s.in_transit}
                                 if all_ships else set())
        if self.fleet_popup:
            self.map_order_ids=tuple(sorted(self.fleet_selected_ids))

    def change_manifest_page(self,delta):
        ships=self.sync_fleet_selection()
        per_page=self.manifest_page_size()
        last=max(0,(len(ships)-1)//per_page)
        self.manifest_page=min(max(0,self.manifest_page+delta),last)
        visible=ships[self.manifest_page*per_page:]
        self.focus=f"fleet_select_{visible[0].id}" if visible and visible[0].owner==PLAYER and not visible[0].in_transit else "fleet_popup_close" if self.fleet_popup else "galaxy_map"

    def plot_fleet_course(self):
        ships=self.sync_fleet_selection()
        if not ships or not self.fleet_selected_ids:
            self.toast("Select at least one ship to send.",True)
            return
        if self.game.strategy_error():
            self.toast(self.game.strategy_error(),True)
            return
        self.inspector_collapsed=False
        self.route_ship_id=None
        self.map_order_ids=tuple(sorted(self.fleet_selected_ids))
        self.game.selected_system=ships[0].system_id
        self.game.selected_planet=None
        self.go("galaxy")
        self.fleet_popup=True
        self.keyboard_mode=False
        self.mouse=(-1,-1)

    def cancel_map_order(self):
        self.close_fleet_popup()

    def fleet_route_target(self):
        if not self.keyboard_mode and not self.map_drag and self.map_background_at(self.mouse):
            # Match the click handler's topmost-first hit testing in dense clusters.
            for sid, rect, _ in reversed(pirate_markers(self,self.map_rect)):
                if rect.collidepoint(self.mouse):
                    return sid
            for guardian, rect, _ in reversed(guardian_markers(self,self.map_rect)):
                if rect.collidepoint(self.mouse):
                    return guardian.system_id
            for system in reversed(self.map_systems()):
                x,y=self.star_pos(system)
                radius=star_hit_radius(self.map_camera.zoom) if clean_map(self) else 18
                rect=black_hole_view.hit_rect((x,y)) if system.kind==black_holes.KIND else pg.Rect(int(x)-radius,int(y)-radius,2*radius,2*radius)
                if rect.collidepoint(self.mouse):
                    return system.id
        return self.game.selected_system

    def send_map_fleet(self,destination,accept_black_hole_risk=False):
        try:
            identifiers=self.map_order_ids
            count=len(identifiers)
            first=self.game.ship_at(identifiers[0])
            origin=first.system_id
            if destination==origin:
                if not first.departure_pending:
                    return
                self.game.cancel_departures(identifiers)
                message=f"Departure cancelled · {count} {'ship remains' if count==1 else 'ships remain'} at {self.game.system_name(origin)}."
            elif first.departure_pending and destination==first.destination:
                # Re-clicking an existing route keeps its saved speed and fuel authorization.
                self.game.selected_system=destination
                self.toast(f"Departure already queued · {turn_label(first.turns_remaining)} to {self.game.system_name(destination)}.")
                return
            else:
                warning=black_holes.risk(self.game,destination)
                if warning and not accept_black_hole_risk and self.game.can_reach(destination, ships=ordered_ships(self)):
                    self.confirm("Unsafe black-hole expedition",f"{count} ships → {self.game.system_name(destination)}. "+warning,
                                 "Send anyway",lambda:self.send_map_fleet(destination,True))
                    return
                duration=self.game.send_ships(identifiers,destination,accept_black_hole_risk=accept_black_hole_risk)
                message=f"Course set to {self.game.system_name(destination)} · {turn_label(duration)} · Click {self.game.system_name(origin)} to cancel before End Turn."
            self.fleet_anchor_id=identifiers[0]
            self.fleet_selected_ids=set(identifiers)
            self.manifest_page=0
            self.game.selected_system=destination
            self.game.selected_planet=None
            self.fleet_popup=True
            if self.save_game(autosave=True):
                self.toast(message)
        except RuleError as exc:
            self.toast(exc,True)

    def open_fleets(self):
        if self.screen=="fleets":
            self.close_fleets()
        elif self.screen in GAME_SCREENS:
            self.fleet_return=self.screen
            self.fleet_return_selection=(self.game.selected_system,self.game.selected_planet)
            self.go("fleets")

    def close_fleets(self):
        self.game.selected_system,self.game.selected_planet=self.fleet_return_selection
        self.go(self.fleet_return)

    def open_shipyard(self,system_id,planet_id):
        self.game.planet_at(system_id,planet_id)
        if self.screen not in ("planet","colony","shipyard","production"):
            self.planet_return="galaxy" if self.screen=="galaxy" else "system"
        self.game.selected_system=system_id
        self.game.selected_planet=planet_id
        self.shipyard_page=0
        self.shipyard_catalog_page=0
        self.go("shipyard")

    def change_fleet_page(self,delta):
        ships=self.game.ships_owned_by()
        last=max(0,(len(ships)-1)//FLEETS_PER_PAGE)
        self.fleet_page=min(max(0,self.fleet_page+delta),last)
        visible=ships[self.fleet_page*FLEETS_PER_PAGE:(self.fleet_page+1)*FLEETS_PER_PAGE]
        if visible:
            ship=visible[0]
            self.inspected_ship_id=ship.id
            self.focus=f"ship_view_{ship.id}" if ship.in_transit else f"ship_send_{ship.id}"
        else:
            self.focus="fleet_build_first"

    def change_shipyard_page(self,delta):
        planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
        last=max(0,(len(planet.construction_queue)-1)//QUEUE_PER_PAGE)
        self.shipyard_page=min(max(0,self.shipyard_page+delta),last)

    def plot_course(self,ship_id):
        try:
            ship=self.game.ship_at(ship_id)
            if ship.in_transit:
                raise RuleError("Wait for this ship to arrive before assigning a new course.")
            self.inspector_collapsed=False
            self.route_ship_id=ship_id
            self.map_order_ids=()
            self.game.selected_system=ship.system_id
            self.game.selected_planet=None
            self.go("galaxy")
        except RuleError as exc:
            self.toast(exc,True)

    def select_star(self,system_id):
        if not black_holes.charted(self.game,self.game.systems[system_id]):
            return
        self.sensor_contact_id=None
        if self.map_order_ids:
            self.send_map_fleet(system_id)
        elif self.fleet_popup:
            ships=self.viewed_fleet()
            if ships and ships[0].owner==PLAYER and not ships[0].in_transit:
                self.toast("Select at least one ship, or close the popup to inspect a system.",True)
            else:
                self.close_fleet_popup()
                self.select_star(system_id)
        elif self.route_ship_id is None:
            if self.game.selected_system != system_id:
                self.game.selected_planet=None
                self.galaxy_planet_page=0
            self.game.selected_system=system_id
            known=self.game.known_system(system_id)
            worlds=system_entries(self.game,known) if known else []
            self.focus="open_system"
            if worlds:
                first=next((p.id for p in worlds if p.colonized),worlds[0].id)
                chosen=self.game.selected_planet if self.game.selected_planet is not None else first
                index=next((i for i,p in enumerate(worlds) if p.id==chosen),0)
                self.galaxy_page_system=system_id
                self.galaxy_planet_page=index//PLANETS_PER_PAGE
                self.focus=entry_key(worlds[index])
        else:
            self.game.selected_system=system_id
            self.game.selected_planet=None
            self.focus="send_course"
        if self.inspector_collapsed and self.route_ship_id is None and not self.map_order_ids:
            self.focus=f"star_{system_id}"

    def send_course(self,accept_black_hole_risk=False):
        try:
            ship=self.game.ship_at(self.route_ship_id)
            destination=self.game.selected_system
            warning=black_holes.risk(self.game,destination)
            if warning and not accept_black_hole_risk and self.game.can_reach(destination, ships=[ship]):
                self.confirm("Unsafe black-hole expedition",f"{ship.name} → {self.game.system_name(destination)}. "+warning,
                             "Send anyway",lambda:self.send_course(True))
                return
            duration=self.game.send_ship(ship.id,destination,accept_black_hole_risk=accept_black_hole_risk)
            self.go("fleets")
            if self.save_game(autosave=True):
                self.toast(f"{ship.name} en route to {self.game.system_name(destination)} · {turn_label(duration)}")
        except RuleError as exc:
            self.toast(exc,True)

    def queue_colony_ship(self):
        self.queue_ship("colony_ship")

    def queue_ship(self,kind):
        try:
            self.game.queue_ship(self.game.selected_system,self.game.selected_planet,kind)
            planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
            self.shipyard_page=(len(planet.construction_queue)-1)//QUEUE_PER_PAGE
            if self.save_game(autosave=True):
                self.toast(f"{self.game.project_spec(kind).name} queued · {planet.construction_queue[-1].resource_cost} RES on start")
        except RuleError as exc:
            self.toast(exc,True)

    def colonize_request(self):
        from .administration import settlement_preview
        from .negotiations import settlement_warning
        system_id,planet_id=self.game.selected_system,self.game.selected_planet
        error=self.game.colonize_error(system_id,planet_id)
        if error:
            self.toast(error,True)
            return
        ship=self.game.colony_ships_at(system_id)[0]
        planet=self.game.planet_at(system_id,planet_id)
        def settle():
            try:
                first = self.game.landing_seat() not in self.game.first_landings
                self.game.colonize(ship.id,system_id,planet_id)
                self.colony_slot=None
                self.go("planet")
                saved = self.save_game(autosave=True)
                if self.screen == "planet" and cinematic_events.show(
                        self, cinematic_events.colony(self.game, planet, first)):
                    return
                if saved:
                    self.toast(f"Colony established on {planet.name} · {planet.population} B inhabitants · Welcome to your empire")
            except RuleError as exc:
                self.toast(exc,True)
        self.confirm(f"Settle {shorten(planet.name,370,29,'title')}?",
                     f"Use {ship.name} to found a colony with {self.game.starting_colonists()} B inhabitants. The ship is consumed. "
                     +settlement_warning(self.game, PLAYER, system_id)+settlement_preview(self.game, system_id),
                     "Establish colony",settle)

    def outpost_request(self):
        from . import outposts
        game = self.game
        sid, pid = game.selected_system, game.selected_planet
        error = outposts.deployment_error(game, sid, pid)
        if error:
            self.toast(error, True)
            return
        ship = outposts.ships_at(game, sid)[0]
        planet = game.planet_at(sid, pid)
        def establish():
            try:
                outposts.deploy(game, ship.id, sid, pid)
                self.save_game(autosave=True)
                self.toast(f"Outpost established on {planet.name} · Fuel range extended")
            except RuleError as exc:
                self.toast(exc, True)
        self.confirm("Establish outpost?",
                     f"Consume {ship.name} to place a refuelling base on {planet.name}. "
                     f"It supplies ships within {game.fuel_range()} ly, has {outposts.OUTPOST_HULL} hull, "
                     "and has no population or production. Only one outpost is allowed per system.",
                     "Establish outpost", establish)

    def attack_outpost_request(self):
        from . import outposts
        game = self.game
        sid, pid = game.selected_system, game.selected_planet
        error = outposts.attack_error(game, sid, pid)
        if error:
            self.toast(error, True)
            return
        planet = game.planet_at(sid, pid)
        damage = outposts.attack_damage(game, sid, pid)
        def attack():
            try:
                message = outposts.attack(game, sid, pid)
                self.save_game(autosave=True)
                self.toast(message)
            except RuleError as exc:
                self.toast(exc, True)
        self.confirm("Attack outpost?",
                     f"Expected hull damage: {damage}; {max(0, planet.outpost_hull-damage)} hull remaining. "
                     "Destruction removes its refuelling coverage. Each armed ship can bombard once per turn. "
                     "This ends treaties and sets relations to -100.", "Attack outpost", attack)

    def reset_empire_view(self):
        self.list_pages={}
        self.specialist_return="empire"
        self.specialist_tab="visitors"
        self.specialist_selected=None
        self.specialist_page=self.specialist_assignment_page=0
        self.empire_return="galaxy"
        self.empire_filter="all"
        self.empire_sort="name"
        self.empire_descending=False
        self.empire_scroll.reset()
        self.rival_page=0
        self.rival_return="empire"
        self.diplomacy_return="galaxy"
        self.diplomacy_return_selection=(0,None)
        self.statistics_metric="population"
        self.statistics_range=0
        self.statistics_hidden=set()
        self.statistics_cursor_turn=None
        self.research_return="galaxy"
        self.research_return_selection=(0,None)
        self.research_branch="construction"
        self.research_tier=1
        self.research_overview=True
        self.research_mode='new'
        self.improvement_module='laser'
        self.improvement_page=0
        self.research_prompt_pending=False
        self.objectives_return="galaxy"
        self.gate_colony_index=0
        self.objectives_tab="overview"

    def open_objectives(self):
        if self.screen=="objectives":
            self.close_objectives()
        elif self.screen in GAME_SCREENS:
            self.objectives_return=self.screen
            self.go("objectives")

    def close_objectives(self):
        self.go(self.objectives_return)

    def change_gate_colony(self,delta):
        self.gate_colony_index=min(max(0,self.gate_colony_index+delta),max(0,len(colonies(self.game,PLAYER))-1))

    def gate_request(self,system_id,planet_id):
        error=self.game.gate_error(system_id,planet_id)
        if error:
            self.toast(error,True)
            return
        planet=self.game.planet_at(system_id,planet_id)
        def build():
            try:
                self.game.queue_gate(system_id,planet_id)
                if self.save_game(autosave=True):
                    self.toast(f"Ascension Gate queued on {planet.name}. Protect it until activation.")
            except RuleError as exc:
                self.toast(exc,True)
        self.confirm("Build the Ascension Gate?",
                     f"Reserve 500 Resources when work begins on {planet.name}, then complete 300 work. Supply 10 energy while charging for five turns without opposing ships in orbit. "
                     "Capturing this colony destroys the gate.","Build gate",build)

    def mothership_action_request(self, ship_id, mode):
        from . import boarding
        error = boarding.error(self.game, ship_id, mode)
        if error:
            self.toast(error, True)
            return
        ship = boarding.target(self.game, ship_id)
        if mode == "destroy":
            def destroy():
                try:
                    recovered = boarding.assault(self.game, ship_id, "destroy")
                    self.game.selected_planet = None
                    self.go("system")
                    self.toast(f"Mothership destroyed. Recovered {recovered} resources.")
                    self.save_game(autosave=True)
                except RuleError as exc:
                    self.toast(exc, True)
            self.confirm("Destroy "+ship.name+"?",
                         f"The habitat and its population will be lost. Recover {boarding.salvage(self.game, ship)} RES in salvage.",
                         "Destroy mothership", destroy)
            return
        self.ground_target = (ship.system_id, ship.habitat.id)
        self.ground_mode = mode
        self.ground_return = "planet"
        self.ground_page = 0
        self.go("ground")

    def invade_request(self):
        system_id,planet_id=self.game.selected_system,self.game.selected_planet
        error=self.game.invasion_error(system_id,planet_id)
        if error:
            self.toast(error,True)
            return
        self.ground_target=(system_id,planet_id)
        self.ground_mode="capture"
        self.ground_return="planet"
        self.ground_page=0
        self.go("ground")

    def reset_ground_view(self):
        self.ground_mode="capture"
        self.ground_target=None
        self.ground_reports=[]
        self.ground_replay=None
        self.ground_return="galaxy"
        self.ground_page=0

    def launch_ground_assault(self):
        if self.ground_target is None or self.ground_reports:
            return
        try:
            planet=self.game.planet_at(*self.ground_target)
            if planet.habitat:
                from . import boarding, motherships
                report=boarding.assault(self.game, motherships.ship_for(self.game, planet).id, self.ground_mode)
            else:
                report=self.game.invade(*self.ground_target)
        except RuleError as exc:
            self.toast(exc,True)
            return
        self.ground_reports.append(report)
        self.ground_target=None
        self.colony_slot=None
        self.go("ground")
        self.save_game(autosave=True)

    def close_ground(self):
        if self.ground_reports:
            self.ground_reports.pop(0)
            self.ground_replay=None
        self.ground_target=None
        self.ground_page=0
        self.go("ground" if self.ground_reports else self.ground_return)
        self.show_first_contact()

    def open_research(self):
        if self.screen=="research":
            self.close_research()
        elif self.screen in GAME_SCREENS:
            self.research_return=self.screen
            self.research_return_selection=(self.game.selected_system,self.game.selected_planet)
            self.research_overview=True
            if self.game.technology.active_improvement:
                self.show_research_project()
            self.research_prompt_pending=False
            self.go("research")

    def needs_research_choice(self):
        from .improvements import MAX_LEVEL, TRACKS, available_targets, key_for
        return (self.game is not None and not self.game.is_observer and self.game.result is None
                and self.game.technology.project is None
                and (any(self.game.technology.status(t)=="available"
                        and t!="ascension_theory" for t in TECHNOLOGIES)
                     or any(self.game.technology.improvements.get(key_for(module, track), 0) < MAX_LEVEL
                            for module in available_targets(self.game.technology) for track in TRACKS)))

    def prompt_idle_research(self, *, allow_news=False):
        """Show the turn's reminder once, after battles and greetings."""
        if not self.research_prompt_pending:
            return
        if not self.needs_research_choice():
            self.research_prompt_pending=False
            return
        if (self.screen not in GAME_SCREENS or self.screen in ("contact","combat","ground","result","council")
                or (self.screen=="news" and not allow_news)
                or self.dialog or self.game.combat is not None or self.ground_reports
                or first_contact.pending(self.game)):
            return
        self.research_prompt_pending=False
        if self.screen=="research":
            self.show_research_overview()
        else:
            self.open_research()

    def show_research_overview(self):
        self.research_mode='new'
        self.research_overview=True
        self.focus=f"research_branch_{self.research_branch}"

    def close_research(self):
        self.game.selected_system,self.game.selected_planet=self.research_return_selection
        self.go(self.research_return)

    def select_research_branch(self,identifier):
        self.research_mode='new'
        self.research_overview=False
        self.research_branch=identifier
        self.research_tier=self.game.technology.next_tier(identifier)
        self.focus=f"research_branch_{identifier}"

    def select_research_tier(self,tier):
        self.research_tier=max(1,min(branch_tiers(self.research_branch)[-1],tier))
        self.focus=f"research_tier_{self.research_tier}"

    def change_research_tier(self,delta):
        if self.research_mode == 'improvements':
            self.change_improvement_page(delta)
        elif not self.research_overview:
            self.select_research_tier(self.research_tier+delta)

    def select_research_mode(self,mode):
        if mode not in ('new', 'improvements'):
            return
        self.research_mode=mode
        if mode == 'new':
            self.research_overview=True
        self.focus='research_mode_'+mode

    def select_improvement(self,identifier):
        from .improvements import available_targets
        from .improvements_view import PER_PAGE
        targets=available_targets(self.game.technology)
        if identifier in targets:
            self.research_mode='improvements'
            self.improvement_module=identifier
            self.improvement_page=targets.index(identifier)//PER_PAGE
            self.focus='improvement_target_'+identifier

    def change_improvement_page(self,delta):
        from .improvements import available_targets
        from .improvements_view import PER_PAGE
        last=max(0,(len(available_targets(self.game.technology))-1)//PER_PAGE)
        self.improvement_page=max(0,min(last,self.improvement_page+delta))

    def show_research_project(self):
        state=self.game.technology
        if state.active_improvement:
            from .improvements import split_key
            self.select_improvement(split_key(state.active_improvement)[0])
        elif state.active:
            self.show_research_technology(state.active)

    def improvement_request(self,identifier):
        from .improvements import project
        error=self.game.improvement_error(identifier)
        if error:
            self.toast(error,True)
            return
        item=project(self.game.technology,identifier)
        try:
            completed=self.game.choose_improvement(identifier)
            if self.save_game(autosave=True):
                self.toast(('Completed ' if completed else 'Research started: ')+item.name+'.')
        except RuleError as exc:
            self.toast(exc,True)

    def show_research_technology(self,identifier):
        technology=TECHNOLOGIES[identifier]
        if technology.branch not in BRANCHES:
            self.open_objectives()
            return
        self.select_research_branch(technology.branch)
        self.select_research_tier(technology.tier)

    def research_request(self,identifier):
        error=self.game.research_error(identifier)
        if error:
            self.toast(error,True)
            return
        technology=TECHNOLOGIES[identifier]
        transferred=self.game.technology.progress
        try:
            discovered=self.game.choose_research(identifier)
            if discovered:
                self.research_tier=self.game.technology.next_tier(self.research_branch)
            if self.save_game(autosave=True):
                message=f"Discovered {discovered.name}." if discovered else f"Research started: {technology.name}."
                if transferred:
                    message+=f" {transferred} RP transferred."
                self.toast(message)
        except RuleError as exc:
            self.toast(exc,True)

    def technology_info_region(self,identifier,rect):
        self.technology_regions.append((identifier,pg.Rect(rect)))

    def show_technology_info(self,identifier):
        if self.dialog or identifier not in TECHNOLOGIES:
            return
        self.dialog={"technology":identifier,"return_focus":self.focus}
        self.focus="dialog_close"
        self.keyboard_mode=True
        self.pressed=None
        self.buttons=[]

    def module_info_region(self,identifier,rect):
        self.module_regions.append((identifier,pg.Rect(rect)))

    def show_designer_info(self,**details):
        if self.dialog:
            return
        self.dialog={"designer_info":True,"kind":self.design_kind,"info_page":0,
                     "return_focus":self.focus,**details}
        self.focus="dialog_close"
        self.keyboard_mode=True
        self.pressed=None
        self.buttons=[]

    def show_design_requirements(self):
        self.show_designer_info(modules=tuple(self.design_modules))

    def change_designer_info_page(self,delta):
        self.dialog["info_page"]=max(0,self.dialog["info_page"]+delta)

    def focus_empire_row(self,restore=True):
        rows=colony_rows(self.game,self.empire_filter,self.empire_sort,self.empire_descending)
        view=self.empire_scroll
        keys=[row_key(system,planet) for system,planet in rows]
        if rows:
            first=min(len(keys)-1,ceil(view.offset/view.row_height))
            self.focus=view.selected if restore and view.selected in keys else keys[first]
            view.selected=self.focus
        else:
            self.focus="empire_filter_all"

    def open_empire(self):
        if self.screen=="empire":
            self.close_empire()
        elif self.screen=="rival":
            self.go("empire")
        elif self.screen in GAME_SCREENS:
            self.empire_return=self.screen
            self.go("empire")

    def close_empire(self):
        self.go(self.empire_return)

    def open_empire_colony(self,system_id,planet_id):
        self.game.planet_at(system_id,planet_id)
        self.empire_scroll.selected=f"empire_colony_{system_id}_{planet_id}"
        self.planet_return="system"
        self.game.selected_system=system_id
        self.game.selected_planet=planet_id
        self.colony_slot=None
        self.go("planet")

    def set_empire_filter(self,filter_by):
        if filter_by not in FILTERS:
            return
        self.empire_filter=filter_by
        self.empire_scroll.reset()
        self.focus_empire_row()

    def sort_empire(self,key):
        if key not in SORT_KEYS:
            return
        self.empire_descending=not self.empire_descending if key==self.empire_sort else key!="name"
        self.empire_sort=key
        self.empire_scroll.reset()
        self.focus_empire_row()

    def change_rival_page(self,delta):
        last=max(0,(len(known_rival_colonies(self.game,self.selected_rival_id()))-1)//5)
        self.rival_page=min(max(0,self.rival_page+delta),last)

    def selected_rival_id(self):
        owners=first_contact.known_opponents(self.game)
        if self.rival_id not in owners:
            self.rival_id=next(iter(owners),None)
        return self.rival_id

    def change_rival(self,delta,system_id=None):
        owners=self.game.opponents_at(system_id) if system_id is not None else first_contact.known_opponents(self.game)
        if owners:
            index=owners.index(self.rival_id) if self.rival_id in owners else 0
            self.rival_id=owners[(index+delta)%len(owners)]
            self.rival_page=0

    def open_rival(self):
        if self.screen=="planet" and self.game.selected_planet is not None:
            planet=(self.selected_habitat().habitat if self.selected_habitat() else
                    self.game.known_system(self.game.selected_system).worlds[self.game.selected_planet])
            if planet.owner in self.game.opponents:
                self.rival_id=planet.owner
        self.rival_return=self.screen if self.screen in ("diplomacy","planet") else "observer" if self.game.is_observer else "empire"
        self.go("rival")

    def open_observer_tab(self,tab):
        self.observer_tab=tab
        self.observer_page=0
        self.go("observer")

    def open_statistics(self):
        self.go("statistics")

    def open_specialists(self):
        if self.screen!="specialists":
            self.specialist_return=self.screen if self.screen in GAME_SCREENS else "empire"
        self.specialist_set_tab("visitors" if specialist_rules.visitors(self.game) else "hired")
        self.go("specialists")

    def close_specialists(self):
        self.go(self.specialist_return)

    def specialist_set_tab(self,tab):
        self.specialist_tab=tab
        self.specialist_selected=None
        self.specialist_page=self.specialist_assignment_page=0

    def specialist_select(self,identifier):
        self.specialist_selected=identifier
        self.specialist_assignment_page=0

    def specialist_change_page(self,delta):
        from .specialist_view import rows, PAGE_SIZE
        self.specialist_page=max(0,min(self.specialist_page+delta,max(0,(len(rows(self))-1)//PAGE_SIZE)))

    def specialist_assignment_page_by(self,delta):
        self.specialist_assignment_page=max(0,self.specialist_assignment_page+delta)

    def specialist_action(self,action,identifier,*args):
        try:
            operations={"hire":specialist_rules.hire,"assign":specialist_rules.assign,
                        "unassign":specialist_rules.unassign,"dismiss":specialist_rules.dismiss}
            operations[action](self.game,identifier,*args)
            name=specialist_rules.person(self.game,identifier).spec.name
            if action=="hire":
                self.specialist_set_tab("hired")
                self.specialist_selected=identifier
            if self.save_game(autosave=True):
                self.toast(name+": "+{"hire":"hired · choose an assignment", "assign":"assignment updated",
                           "unassign":"returned to reserve · salary continues", "dismiss":"dismissed · salary ended"}[action])
        except RuleError as exc:
            self.toast(exc,True)

    def specialist_dismiss(self,identifier):
        p=specialist_rules.person(self.game,identifier)
        self.confirm("Dismiss "+p.spec.name+"?", f"Their {p.spec.salary} CR/turn salary ends immediately. The hiring fee is not refunded. They keep their experience and may later visit another empire's Hub.",
                     "Dismiss", lambda:self.specialist_action("dismiss",identifier))

    def close_statistics(self):
        self.go("observer" if self.game.is_observer else "diplomacy")

    def set_statistics_metric(self,metric):
        if metric in STATISTIC_METRICS:
            self.statistics_metric=metric

    def set_statistics_range(self,span):
        self.statistics_range=span

    def toggle_statistics_empire(self,owner):
        if owner in self.statistics_hidden:
            self.statistics_hidden.remove(owner)
        else:
            self.statistics_hidden.add(owner)

    def open_observed_empire(self,owner):
        self.rival_id=owner
        self.rival_return="observer"
        self.go("rival")

    def change_observer_page(self,delta):
        self.observer_page=max(0,self.observer_page+delta)

    def open_diplomacy(self):
        if self.screen=="diplomacy":
            self.close_diplomacy()
        elif self.screen=="statistics":
            self.close_statistics()
        elif self.screen in GAME_SCREENS:
            self.diplomacy_return=self.screen
            self.diplomacy_return_selection=(self.game.selected_system,self.game.selected_planet)
            self.go("diplomacy")

    def show_first_contact(self, return_screen=None):
        pending=first_contact.pending(self.game)
        if not pending or self.screen=="contact" or self.game.result is not None or self.game.council.pending:
            return False
        self.contact_return=return_screen or self.screen
        self.contact_owner=pending[0]
        self.contact_replay=False
        self.go("contact")
        return True

    def replay_greeting(self):
        owner=self.selected_rival_id()
        if owner is not None:
            self.contact_owner=owner
            self.contact_return="diplomacy"
            self.contact_replay=True
            self.go("contact")

    def finish_contact(self):
        if self.contact_replay:
            self.contact_replay=False
            self.go(self.contact_return)
            return
        first_contact.acknowledge(self.game,self.contact_owner)
        pending=first_contact.pending(self.game)
        if pending:
            self.contact_owner=pending[0]
            self.go("contact")
        else:
            self.go(self.contact_return)
        self.save_game(autosave=True)

    def skip_contacts(self):
        for owner in first_contact.pending(self.game):
            first_contact.acknowledge(self.game,owner)
        self.go(self.contact_return)
        self.save_game(autosave=True)

    def draw_contact(self):
        draw_contact(self)

    def open_council(self):
        self.go("council")

    def cast_council_vote(self,candidate):
        try:
            self.game.council_vote(candidate)
            self.go("council")
            self.save_game(autosave=True)
        except RuleError as exc:
            self.toast(exc,True)

    def decide_council(self,accept):
        try:
            self.game.council_ruling(accept)
            self.go("result" if self.game.result else "galaxy")
            self.save_game(autosave=True)
        except RuleError as exc:
            self.toast(exc,True)

    def draw_council(self):
        draw_council(self)

    def close_diplomacy(self):
        if envoy.live(self):
            envoy.back(self)
            return
        self.game.selected_system,self.game.selected_planet=self.diplomacy_return_selection
        self.go(self.diplomacy_return)

    def diplomatic_action(self,action):
        target=self.selected_rival_id()
        def perform():
            try:
                message=self.game.diplomacy_action(action,target)
                if envoy.live(self) and self.transmission.owner==target:
                    self.transmission.respond(action,message)
                    self.focus="audience_contacts"
                    self.buttons=[]
                self.save_game(autosave=True)
            except RuleError as exc:
                self.toast(exc,True)
        if action == "declare_war":
            self.confirm("Declare war?",
                         "Relations become -100. All agreements with this empire end, including any coalition with them. Broken promises are remembered. Their coalition partners may join the war against you; your offensive declaration does not enlist your own partners.",
                         "Declare war",perform)
        elif action.startswith("end_"):
            title=diplomacy_balance.TREATIES[action[4:]].lower()
            extra = (" The included trade pact, non-aggression pact and shared scanners all end." if action=="end_friendship" else "")
            self.confirm(f"End the {title}?",
                         f"Its benefits stop immediately for both empires. Relations fall by {personality(self.game,target).breach} and new treaty offers wait {diplomacy_balance.OFFER_COOLDOWN} turns. "
                         "Trade and research can end below zero relations."+extra,
                         "End agreement",perform)
        else:
            perform()

    def add_rival(self):
        try:
            planet=self.game.add_opponent()
            if self.save_game(autosave=True):
                location="Explore to locate its worlds" if self.game.fog_of_war else f"Established on {planet.name}"
                self.toast(f"Helios Directorate · {location} · Autosaved")
            self.show_first_contact()
        except RuleError as exc:
            self.toast(exc,True)

    def survey_rival_colony(self,system_id,planet_id):
        self.open_system(system_id)
        self.open_planet(planet_id)

    def cycle_system(self,delta):
        self.game.selected_system=(self.game.selected_system+delta)%len(self.game.systems)
        self.game.selected_planet=None
        if self.screen=="system":
            self.go("system")
        else:
            self.focus=f"star_{self.game.selected_system}"
            self.keyboard_mode=True
            self.ensure_map_system(self.game.selected_system)

    def cycle_planet(self,delta):
        if self.selected_habitat():
            from .motherships import homes
            ships = homes(self.game, self.selected_habitat().owner)
            self.open_mothership(ships[(ships.index(self.selected_habitat())+delta)%len(ships)].id)
            return
        known=self.game.known_system(self.game.selected_system)
        worlds=known.worlds if known else []
        if not worlds:
            return
        current=self.game.selected_planet
        if current is None:
            current=-1 if delta>0 else 0
        self.game.selected_planet=(current+delta)%len(worlds)
        self.colony_slot=None
        self.shipyard_page=0
        self.shipyard_catalog_page=0
        if self.screen in ("planet","colony","shipyard"):
            self.go(self.screen)
        else:
            self.focus=f"world_{self.game.selected_planet}"
            self.keyboard_mode=True

    def pause(self):
        if self.screen in GAME_SCREENS:
            self.pause_return=self.screen
        self.go("pause")

    def resume(self):
        self.go(self.pause_return)

    def click_sound(self):
        self.audio.play_click(self.settings["sound"])

    def set_fullscreen(self,enabled):
        try:
            if enabled:
                if not self.window.get_flags() & pg.FULLSCREEN:
                    self.windowed_size=self.window.get_size()
                self.window=pg.display.set_mode((0,0),pg.FULLSCREEN)
            else:
                self.window=pg.display.set_mode(self.windowed_size,pg.RESIZABLE)
            self.settings["fullscreen"]=enabled
        except pg.error:
            self.settings["fullscreen"]=False
            self.window=pg.display.set_mode(self.windowed_size,pg.RESIZABLE)
            self.toast("Fullscreen is unavailable on this display.",True)

    def toggle_setting(self,key):
        if key=="fullscreen":
            self.set_fullscreen(not self.settings[key])
        else:
            self.settings[key]=not self.settings[key]
        if key=="music":
            self.audio.apply_music(self.settings["music"],self.settings["music_volume"])
        self.save_preferences()

    def change_music_volume(self,delta):
        self.settings["music_volume"]=max(0,min(100,self.settings["music_volume"]+delta))
        self.audio.apply_music(self.settings["music"],self.settings["music_volume"])
        self.save_preferences()

    def empire_color(self,owner):
        return empire_color(owner,self.settings["galaxy_palette"],game=self.game)

    def set_galaxy_palette(self,palette):
        if palette not in PLAYER_PALETTES:
            return
        self.settings["galaxy_palette"]=palette
        self.save_preferences()

    def set_galaxy_style(self,style):
        if style not in GALAXY_STYLES:
            return
        self.settings["galaxy_style"]=style
        self.save_preferences()

    def save_preferences(self):
        try:
            self.storage.save_settings(self.settings)
        except SaveError as exc:
            self.toast(exc,True)

    def set_ui_scale(self,value):
        if type(value) is not int or value not in UI_SCALES:
            return
        self.settings['ui_scale']=value
        self.display_view.offset=[0,0]
        self.display_view.focus=None
        self.pressed=None
        self.save_preferences()

    def show_settings(self,return_to="menu"):
        self.settings_return=return_to
        self.settings_section=None
        self.go("settings")
        self.focus="settings_category_graphics"

    def select_settings_section(self,section):
        if section not in SETTINGS_SECTIONS:
            return
        self.settings_section=section
        self.go("settings")
        self.focus=SETTINGS_SECTIONS[section][2]

    def back_from_settings(self):
        if self.settings_section is None:
            self.go(self.settings_return)
        else:
            section=self.settings_section
            self.settings_section=None
            self.go("settings")
            self.focus="settings_category_"+section

    def edit_field(self,name):
        self.field=name
        self.select_all=True
        pg.key.start_text_input()

    def start_game(self):
        if self.local_setup:
            return hotseat_view.start(self)
        try:
            self.game=new_game(self.empire,self.size,int(self.seed) if self.seed else None,
                               race_id=self.race_id,rival_count=self.rival_count,fog_of_war=self.fog_of_war,
                               victory_conditions=self.victory_conditions,with_encounters=self.with_encounters)
        except (ValueError,SaveError) as exc:
            self.toast(str(exc),True)
            return
        self.colony_slot=None
        self.reset_empire_view()
        self.reset_fleet_view()
        self.reset_combat_view()
        self.reset_ground_view()
        self.go("galaxy")
        self.save_game(autosave=True)
        self.show_first_contact()

    def toggle_encounters(self):
        self.with_encounters=not self.with_encounters

    def toggle_fog_of_war(self):
        if self.local_setup:
            self.local_setup.fog_of_war = not self.local_setup.fog_of_war
        else:
            self.fog_of_war=not self.fog_of_war

    def toggle_victory_condition(self,condition):
        if self.local_setup:
            if condition in ("conquest", "race"):
                self.local_setup.conditions = tuple(c for c in ("conquest", "race")
                    if (c in self.local_setup.conditions) != (c == condition))
            return
        self.victory_conditions=tuple(c for c in CONDITIONS if (c in self.victory_conditions) != (c==condition))
        self.field=None
        pg.key.stop_text_input()

    def open_exploration(self):
        if self.screen=="exploration":
            self.close_exploration()
        elif self.screen in GAME_SCREENS:
            self.exploration_return=self.screen
            self.exploration_return_selection=(self.game.selected_system,self.game.selected_planet)
            self.go("exploration")

    def open_news(self):
        self.news_page=0
        self.go("galaxy" if self.screen=="news" else "news")

    def open_info(self):
        if self.dialog or self.field:
            return
        if self.screen=="info":
            self.close_info()
        elif self.game is not None and self.screen in (*GAME_SCREENS,"pause"):
            self.info_return,self.info_focus=self.screen,self.focus
            # A read-only overlay must not trigger go()'s order resets, news
            # read markers, research prompts or other screen-entry actions.
            self.screen="info"
            self.buttons=[]
            self.technology_regions=[]
            self.pressed=None
            self.focus="info_article_"+self.info_article

    def close_info(self):
        if self.screen!="info":
            return
        self.screen,self.focus=self.info_return,self.info_focus
        self.buttons=[]
        self.technology_regions=[]
        self.pressed=None
        if self.screen=="combat":
            self.combat_last_update=self.time
            self.combat_ai_due=self.time+.8

    def select_info_category(self,category):
        if category not in CATEGORIES:
            return
        self.info_category=category
        self.info_page=self.info_scroll=0
        self.info_article=category_articles(category)[0].id

    def select_info_article(self,identifier):
        entries=category_articles(self.info_category)
        for index,article in enumerate(entries):
            if article.id==identifier:
                self.info_article=identifier
                self.info_page=index//ARTICLES_PER_PAGE
                self.info_scroll=0
                self.focus="info_article_"+identifier
                return

    def change_info_page(self,delta):
        entries=category_articles(self.info_category)
        page=max(0,min((len(entries)-1)//ARTICLES_PER_PAGE,self.info_page+delta))
        if page!=self.info_page:
            self.select_info_article(entries[page*ARTICLES_PER_PAGE].id)

    def change_news_page(self,delta):
        last=max(0,(len(news_rules.entries(self.game))-1)//NEWS_PER_PAGE)
        self.news_page=min(max(0,self.news_page+delta),last)

    def close_exploration(self):
        self.game.selected_system,self.game.selected_planet=self.exploration_return_selection
        self.go(self.exploration_return)

    def change_exploration_page(self,delta):
        count=sum(d.owner==PLAYER for d in self.game.exploration.discoveries)
        last=max(0,(count-1)//FINDS_PER_PAGE)
        self.exploration_page=min(max(0,self.exploration_page+delta),last)

    def open_scout_shipyard(self):
        home=self.game.headquarters()
        if home:
            self.open_shipyard(home[0].id,home[1].id)
            self.focus="build_scout"
            self.keyboard_mode=True

    def save_game(self,autosave=False):
        if self.game is None:
            return True
        if autosave and not self.settings["autosave"]:
            return True
        try:
            self.storage.save(self.game,autosave=autosave)
            if not autosave:
                self.show_saved()
            return True
        except SaveError as exc:
            self.toast(exc,True)
            return False

    def load_game(self,path):
        try:
            state,_=self.storage.load(path)
        except SaveError as exc:
            self.toast(exc,True)
            return
        self.game=state
        self.notice=""
        self.notice_until=0.0
        self.notice_error=False
        self.saved_until=0.0
        self.design_campaign=None
        self.colony_slot=None
        self.reset_empire_view()
        self.reset_fleet_view()
        self.reset_combat_view()
        self.reset_ground_view()
        if self.game.hotseat:
            hotseat_view.cover(self)
            return
        self.go("galaxy")
        self.show_first_contact()

    def advance_turn(self):
        if self.turn_busy:
            return
        self.turn_generation+=1
        if self.screen=="contact":
            return
        if self.ground_reports or self.screen=="ground":
            self.go("ground")
            return
        if self.game.result is not None:
            self.go("result")
            return
        if self.game.combat is not None:
            self.go("combat")
            self.toast("Resolve the battle before advancing the campaign.",True)
            return
        if self.game.council.pending:
            self.go("council")
            return
        demands = self.game.incoming_tribute()
        if demands:
            self.show_diplomatic_affairs('tribute', demands[0].sender)
            return
        location=(self.game.campaign_id,self.game.selected_system,self.game.selected_planet)
        if self.screen in ("planet","production","colony","shipyard") and self.idle_colony_review==location:
            self.default_idle_production(location)
        if self.game.hotseat:
            hotseat_view.finish(self)
            return
        self.collect_idle_colonies()
        if self.prompt_idle_colony(force=True):
            return
        # An unissued map order is a UI selection, never an automatic next-turn order.
        self.clear_worker_selection()
        self.close_fleet_popup()
        clear_gesture(self)
        self.pressed=None
        self.turn_busy=True
        try:
            self.draw_turn_progress()
            self.present()
            self.finish_turn()
        finally:
            self.turn_busy=False
            self.pressed=None
            self.render()
            self.present()
            # Inputs entered while the progress panel was visible must not act
            # on the new turn or a newly opened battle/report. Keep quit, window,
            # mouse motion and key-release events so the app remains usable.
            pg.event.clear(TURN_INPUT_EVENTS)

    def draw_turn_progress(self):
        self.backdrop.dim(self.canvas)
        panel(self.canvas,(420,365,600,170))
        text(self.canvas,"Processing turn…",(460,400),30,INK,"title")
        text(self.canvas,f"Turn {self.game.turn+1} · Please wait",(462,462),16,CYAN)

    def finish_turn(self):
        report=self.game.advance_turn()
        if self.game.is_observer:
            if self.game.result is not None:
                self.go("result")
            self.save_game(autosave=True)
            return
        self.research_prompt_pending=self.needs_research_choice()
        self.collect_idle_colonies()
        self.idle_colony_review=None
        if report.discoveries:
            self.research_tier=self.game.technology.next_tier(self.research_branch)
        if report.ground_battles:
            self.ground_reports.extend(report.ground_battles)
            self.ground_return="galaxy"
            self.ground_page=0
            self.go("ground")
        elif self.game.result is not None:
            self.go("result")
        elif self.game.combat is not None:
            self.reset_combat_view()
            self.go("combat")
        elif self.game.council.pending:
            self.go("council")
        if self.screen=="empire":
            self.focus_empire_row()
        self.show_first_contact()
        self.prompt_idle_research(allow_news=True)
        self.prompt_idle_colony(force=True)
        self.save_game(autosave=True)

    def reset_combat_view(self):
        self.combat_auto=False
        self.combat_ship_id=None
        self.combat_target_id=None
        self.combat_camera_row=0
        self.combat_camera_col=0
        self.combat_zoom=1.0
        self.combat_drag=None
        self.combat_animation=None
        self.combat_last_update=self.time
        self.combat_ai_due=self.time+.8

    def sync_combat_selection(self):
        battle=self.game.combat
        if battle is None:
            return
        ready=battle.ready(PLAYER) if battle.status=="active" else []
        targets=battle.fleet(battle.enemy(PLAYER))
        if not any(s.id==self.combat_ship_id for s in ready):
            self.combat_ship_id=ready[0].id if ready else None
        if not any(s.id==self.combat_target_id for s in targets):
            self.combat_target_id=targets[0].id if targets else None
        if battle.active_owner==PLAYER and self.combat_ship_id is not None:
            combat_camera.reveal(self, geometry.cells(battle.ship(self.combat_ship_id)))

    def combat_input_ready(self):
        return (self.screen=="combat" and not self.dialog and not self.combat_auto and self.game is not None
                and self.game.combat is not None and self.game.combat.status=="active"
                and self.game.combat.active_owner==PLAYER and self.combat_animation is None)

    def toggle_combat_auto(self):
        if (self.screen!="combat" or self.dialog or self.field or self.game is None
                or self.game.combat is None or self.game.combat.status!="active"):
            return
        self.combat_auto=not self.combat_auto
        self.combat_ai_due=self.time+.4
        # Taking control stops future orders; an already applied action still
        # finishes its animation and keeps its spent movement / weapon use.
        if not self.combat_auto and self.combat_animation is None:
            self.sync_combat_selection()
        self.focus="combat_auto"

    def pan_combat(self,delta,dx=0):
        combat_camera.pan(self, dx=dx, dy=delta)

    def zoom_combat(self,delta,anchor=None):
        combat_camera.zoom(self, delta, anchor)

    def reset_combat_camera(self):
        combat_camera.reset(self)

    def next_combat_ship(self):
        if not self.combat_input_ready():
            return
        ready=self.game.combat.ready(PLAYER)
        if ready:
            identifiers=[s.id for s in ready]
            index=identifiers.index(self.combat_ship_id) if self.combat_ship_id in identifiers else -1
            self.combat_ship_id=identifiers[(index+1)%len(identifiers)]
            combat_camera.reveal(self, geometry.cells(self.game.combat.ship(self.combat_ship_id)))

    def engage_request(self,system_id,target=None):
        opponents=self.game.opponents_at(system_id)
        target=target or (self.rival_id if self.rival_id in opponents else opponents[0] if opponents else None)
        error=self.game.engagement_error(system_id,target=target)
        if error:
            self.toast(error,True)
            return
        own=len(self.game.fleet_at(system_id))+len(defenses.bases(self.game,system_id,PLAYER))
        rival=len(self.game.fleet_at(system_id,target))+len(defenses.bases(self.game,system_id,target))
        def engage():
            try:
                self.game.start_combat(system_id,target=target)
                self.reset_combat_view()
                self.go("combat")
                self.save_game(autosave=True)
                self.show_first_contact()
            except RuleError as exc:
                self.toast(exc,True)
        from .monsters import alive_at
        guardian=alive_at(self.game,system_id)
        if guardian:
            self.confirm("Face the system guardian?",
                         f"Your {own} ships face the {guardian.spec.name}. Prize: {guardian.spec.reward}. "
                         "Your fleet acts first. Fight or retreat; ship losses are permanent.",
                         "Face guardian",engage)
            return
        self.confirm("Engage the opposing fleet?",
                     f"Commit your {own} ships and defense units against {rival} units of {self.game.empire_name_for(target)} at {self.game.system_name(system_id)}. "
                     "Combat ends trade and research agreements and sets relations to -100. Ship losses are permanent.",
                     "Engage fleet",engage)

    def select_combat_ship(self,owner,ship_id):
        if not self.combat_input_ready():
            return
        ship=self.game.combat.ship(ship_id)
        if ship is None or ship.hull<=0 or ship.owner!=owner:
            return
        if owner==PLAYER:
            self.combat_ship_id=ship_id
        else:
            self.combat_target_id=ship_id
            self.focus="combat_fire"

    def after_combat_action(self,event):
        battle=self.game.combat
        ship=battle.ship(event.get("ship_id"))
        if self.combat_auto and ship is not None and ship.owner==PLAYER:
            self.combat_ship_id=ship.id
            if event.get("target_id") is not None:
                self.combat_target_id=event["target_id"]
        if battle.status!="active":
            self.combat_auto=False
        self.combat_animation=CombatAnimation.from_action(self.game.combat,event)
        if self.combat_animation:
            self.combat_animation.play_audio(self.audio,self.settings["sound"])
        self.combat_last_update=self.time
        if self.combat_animation:
            points=self.combat_animation.path
            if self.combat_animation.kind=="move" and ship is not None:
                points=geometry.cells(ship,points[0])+geometry.cells(ship,points[-1])
            combat_camera.reveal(self,points)
        else:
            self.sync_combat_selection()
        self.combat_ai_due=self.time+.4
        self.save_game(autosave=True)
        self.focus=("combat_continue" if battle.status!="active" and not self.combat_animation
                    else "combat_auto" if self.combat_auto else "combat_end_turn")

    def move_combat_ship(self,x,y):
        if not self.combat_input_ready():
            return
        try:
            path=self.game.combat_move(self.combat_ship_id,x,y)
            self.after_combat_action({"kind":"move","ship_id":self.combat_ship_id,"path":path})
        except RuleError as exc:
            self.toast(exc,True)

    def combat_action(self,action):
        if not self.combat_input_ready():
            return
        try:
            event={"kind":action}
            if action=="fire":
                target=self.game.combat.ship(self.combat_target_id)
                ship=self.game.combat.ship(self.combat_ship_id)
                weapons=tuple(dict.fromkeys(w for w,_ in ship.volley(target, self.game.combat))) if ship and target else ()
                shields=target.shields if target else 0
                from .fleet_support import screen_sources
                support_ids=screen_sources(self.game.combat,target)
                damage=self.game.combat_fire(self.combat_ship_id,self.combat_target_id)
                event.update(ship_id=self.combat_ship_id,target_id=self.combat_target_id,damage=damage,
                             missed=damage==0 and target.shields==shields,weapons=weapons,support_ids=support_ids,
                             absorbed=max(0,shields-target.shields))
            elif action=="launch":
                drones=self.game.combat_launch_drones(self.combat_ship_id,role=getattr(self,"combat_drone_role",None))
                event.update(ship_id=self.combat_ship_id,drone_ids=drones)
            elif action=="hold":
                self.game.combat_hold(self.combat_ship_id)
            elif action=="retreat":
                self.game.combat_retreat()
            elif action=="end_turn":
                event["flights"]=self.game.combat_end_turn()
            else:
                return
            self.after_combat_action(event)
        except RuleError as exc:
            self.toast(exc,True)

    def retreat_request(self):
        if not self.combat_input_ready():
            return
        destination=retreat_destination(self.game)
        if destination is None:
            self.toast("No safe retreat destination is available.",True)
            return
        duration=self.game.travel_turns(self.game.systems[self.game.combat.system_id],destination)
        self.confirm("Withdraw the whole fleet?",
                     f"All surviving ships will retreat to {self.game.system_name(destination.id)}, arriving in {turn_label(duration)}. "
                     "Damage is retained and the opposing fleet holds this system's orbit.",
                     "Retreat fleet",lambda:self.combat_action("retreat"))

    def update_combat(self):
        delta=max(0,self.time-self.combat_last_update)
        self.combat_last_update=self.time
        if self.screen!="combat" or self.dialog or self.game is None or self.game.combat is None:
            return
        if self.game.combat.status!="active":
            self.combat_auto=False
        if self.combat_animation:
            self.combat_animation.elapsed+=delta
            self.combat_animation.play_audio(self.audio,self.settings["sound"])
            if self.combat_animation.finished:
                self.combat_animation=None
                self.sync_combat_selection()
                self.combat_ai_due=self.time+.35
                self.focus=("combat_continue" if self.game.combat.status!="active"
                            else "combat_auto" if self.combat_auto else "combat_end_turn")
            return
        if (self.game.combat.status=="active" and (self.combat_auto or self.game.combat.active_owner!=PLAYER)
                and self.time>=self.combat_ai_due):
            self.after_combat_action(self.game.combat_ai_action())

    def finish_combat(self):
        if self.combat_animation:
            return
        try:
            system_id=self.game.finish_combat()
            self.reset_combat_view()
            self.open_system(system_id)
            self.save_game(autosave=True)
            self.show_first_contact()
        except RuleError as exc:
            self.toast(exc,True)

    def select_colony_slot(self,index):
        self.colony_slot=index

    def show_alignment(self,owner=None):
        from .first_contact import known
        if self.dialog or not self.game:
            return
        if owner is not None and not known(self.game,PLAYER,owner):
            return
        self.dialog={"alignment_info":True,"alignment_matrix":owner is None,"return_focus":self.focus}
        if owner is not None:
            self.dialog["alignment_owner"]=owner
        self.focus="dialog_close"
        self.keyboard_mode=True
        self.pressed=None
        self.buttons=[]

    def show_diplomatic_affairs(self,tab='coalitions',owner=None):
        from .first_contact import known
        if self.dialog or not self.game or self.game.is_observer:
            return
        owner = owner or self.selected_rival_id()
        if owner not in self.game.opponents or not known(self.game, PLAYER, owner):
            return
        self.dialog={'diplomatic_affairs':True,'affairs_tab':tab,'affairs_owner':owner,'return_focus':self.focus}
        self.focus='dialog_close'
        self.keyboard_mode=True
        self.pressed=None
        self.buttons=[]

    def show_population_info(self):
        from .population_info import describe
        if self.dialog or self.screen!="planet" or self.game.selected_planet is None:
            return
        game=self.game
        home=self.selected_habitat()
        system=game.known_system(game.selected_system)
        if not home and system is None:
            return
        planet=home.habitat if home else system.worlds[game.selected_planet]
        if planet.is_gas_giant:
            return
        info=describe(game,planet,live=bool(home) or game.system_visible(game.selected_system))
        self.dialog={"population_info":info,"info_page":0,"return_focus":self.focus}
        self.focus="dialog_cancel"
        self.keyboard_mode=True
        self.pressed=None
        self.buttons=[]

    def show_strain_info(self):
        from .strain_info import describe
        if self.dialog or not self.game or self.screen!="planet" or self.game.selected_planet is None:
            return
        game=self.game
        if not self.selected_habitat() and not game.system_visible(game.selected_system):
            return
        planet=game.planet_at(game.selected_system,game.selected_planet)
        if not planet.colonized or (planet.owner!=PLAYER and not game.is_observer):
            return
        self.dialog={"strain_info":describe(game,planet),"info_page":0,"return_focus":self.focus}
        self.focus="dialog_cancel"
        self.keyboard_mode=True
        self.pressed=None
        self.buttons=[]

    def show_output_breakdown(self,kind):
        from .production_breakdown import describe
        planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
        if not planet.colonized or (planet.owner!=PLAYER and not self.game.is_observer):
            return
        self.dialog={"output_breakdown":describe(self.game,planet,kind),"info_page":0,"return_focus":self.focus}
        self.buttons=[]
        self.focus="dialog_cancel"

    def clear_worker_selection(self):
        self.worker_source=None
        self.worker_count=0

    def adjust_worker_selection(self,delta):
        planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
        available=getattr(planet,self.worker_source)
        if available:
            self.worker_count=max(1,min(available,self.worker_count+delta))
        else:
            self.clear_worker_selection()

    def select_worker_role(self,role,quantity=None):
        planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
        if planet.owner!=PLAYER or self.game.strategy_error():
            return
        if self.worker_source==role:
            self.clear_worker_selection()
        elif self.worker_source is None:
            if getattr(planet,role)>0:
                self.worker_source=role
                x=None if self.keyboard_mode else self.mouse[0]
                if self.campaign_page and self.campaign_page.side:
                    from .colony_dashboard import selected_count
                    rect=next((b.rect for b in self.buttons if b.key=='worker_'+role),None)
                    self.worker_count=quantity or (selected_count(rect,getattr(planet,role),x) if rect else 1)
                else:
                    self.worker_count=worker_selection_count(getattr(planet,role),x)
        else:
            try:
                self.game.move_worker(self.game.selected_system,self.game.selected_planet,self.worker_source,role,count=self.worker_count)
                self.clear_worker_selection()
                self.save_game(autosave=True)
            except RuleError as exc:
                self.clear_worker_selection()
                self.toast(exc,True)

    def open_production(self):
        self.production_page=0
        self.catalog_page=0
        self.ship_catalog_page=0
        self.go("production")

    def open_designer(self):
        if not self.game or self.game.strategy_error():
            return
        if self.design_campaign != self.game.campaign_id:
            self.new_design()
            self.design_page=0
            self.design_campaign=self.game.campaign_id
        self.designer_return=self.screen if self.screen in GAME_SCREENS and self.screen!="designer" else "fleets"
        self.design_location=(self.game.selected_system,self.game.selected_planet)
        self.go("designer")

    def new_design(self):
        from .designer_controls import new
        new(self)

    def load_design(self,design):
        from .designer_controls import load
        load(self,design)
        self.field=None
        pg.key.stop_text_input()

    def choose_design_hull(self,kind):
        from .designer_controls import choose_hull
        choose_hull(self,kind)

    def change_design_module(self,identifier,amount):
        from .designer_controls import change_module
        change_module(self,identifier,amount)

    def design_page_change(self,delta):
        from .designer_controls import DESIGNS_PER_PAGE
        self.design_page=max(0,min(max(0,(len(self.game.designs)-1)//DESIGNS_PER_PAGE),self.design_page+delta))

    def filter_design_modules(self,category):
        from .designer_controls import select
        from .ship_fitting import mounts_for
        group={"defense":"core","support":"core","all":"weapon"}.get(category,category)
        slot=next((s for s in mounts_for(self.design_kind) if s.category==group),None)
        if slot:
            select(self,slot.id)

    def design_module_page_change(self,delta):
        from .designer_controls import change_page
        change_page(self,delta)

    def auto_fit_design(self):
        from .auto_designs import auto_design
        state=self.game.technology
        design=auto_design(self.design_kind,tuple(sorted(state.completed)),state.legacy_starships,planning=True)
        if design:
            from .designer_controls import set_modules, select
            set_modules(self,design.modules,design.mounts)
            select(self,"core_1")
        else:
            self.toast("No valid loadout fits this hull's slots.",True)

    def design_colony(self):
        colonies=self.game.settlements(PLAYER)
        return next(((s,p) for s,p in colonies if (s.id,p.id)==self.design_location), colonies[0] if colonies else None)

    def cycle_design_colony(self,delta):
        colonies=[(s.id,p.id) for s,p in self.game.settlements(PLAYER)]
        colony=self.design_colony()
        if colony:
            index=colonies.index((colony[0].id,colony[1].id))
            self.design_location=colonies[(index+delta)%len(colonies)]

    def save_ship_design(self,copy=False):
        try:
            from .designer_controls import error, DESIGNS_PER_PAGE
            if issue := error(self):
                raise RuleError(issue)
            current=draft(self)
            design=self.game.save_design(self.design_name,self.design_kind,current.modules,None if copy else self.design_id,
                                         mounts=current.mounts if current.fit_version==3 else None)
            self.load_design(design)
            self.design_page=self.game.designs.index(design)//DESIGNS_PER_PAGE
            if self.save_game(autosave=True):
                self.toast(f"{design.name} saved · Existing ships and orders retain their equipment")
        except RuleError as exc:
            self.toast(exc,True)

    def build_ship_design(self):
        colony=self.design_colony()
        saved=self.game.design_for(self.design_id)
        if colony is None or saved!=draft(self):
            self.toast("Save your design and select a colony first.",True)
            return
        try:
            self.game.queue_ship(colony[0].id,colony[1].id,saved.id)
            if self.save_game(autosave=True):
                self.toast(f"{saved.name} queued at {colony[1].name}")
        except RuleError as exc:
            self.toast(exc,True)

    def change_production_page(self,delta):
        planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
        self.production_page=max(0,min(max(0,(len(planet.construction_queue)-1)//6),self.production_page+delta))

    def production_card_at(self,pos):
        return next((item for item,rect in self.production_cards.items() if rect.collidepoint(pos)),None)

    def click_production_card(self,item,event,*,on_button):
        previous=self.last_production_click
        now=pg.time.get_ticks()
        self.last_production_click=(item,now,event.pos,on_button)
        activate=on_button
        if previous:
            previous_item,when,position,used_button=previous
            clicks=getattr(event,"clicks",None)
            if clicks is None:
                double=not (on_button and used_button) and now-when<=400 and dist(event.pos,position)<=6
            else:
                double=clicks>=2
            if double and (previous_item==item or used_button):
                # Queue acts on the first click and can move another card under the pointer.
                self.last_production_click=None
                activate=not used_button
        if activate:
            button=next(b for b in self.buttons if b.key=="production_build_"+item)
            self.activate(button)

    def choose_production(self,item_id):
        from .surface_construction import begin_preview
        if begin_preview(self,item_id):
            return
        self.surface_build_request=None
        try:
            self.game.queue_project(self.game.selected_system,self.game.selected_planet,item_id)
            planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
            self.production_page=max(0,(len(planet.construction_queue)-1)//6)
            if self.save_game(autosave=True):
                message=("Trade Goods selected · Queued projects keep their progress" if planet.trade_goods else
                         f"{display_name(self.game.project_spec(item_id), planet.habitat)} added to queue · Choose another project or return to overview")
                self.toast(message)
        except RuleError as exc:
            self.toast(exc,True)

    def prioritize_production(self,index):
        try:
            self.game.prioritize_construction(self.game.selected_system,self.game.selected_planet,index)
            self.production_page=0
            self.save_game(autosave=True)
        except RuleError as exc:
            self.toast(exc,True)

    def buy_production_request(self):
        sid,pid=self.game.selected_system,self.game.selected_planet
        error=self.game.buy_construction_error(sid,pid)
        if error:
            self.toast(error,True)
            return
        planet=self.game.planet_at(sid,pid)
        project=planet.construction_queue[0]
        name=display_name(project.spec, planet.habitat)
        price=self.game.buy_construction_cost(sid,pid)
        def buy():
            try:
                queue=self.game.planet_at(sid,pid).construction_queue
                if not queue or queue[0] is not project:
                    raise RuleError("The current project changed. Please review its new price.")
                self.game.buy_construction(sid,pid)
                if self.save_game(autosave=True):
                    self.toast(f"{name} completed · {price} CR paid")
            except RuleError as exc:
                self.toast(exc,True)
        self.confirm("Buy current production?",f"Finish {name} immediately for {price} credits (2 CR per remaining work). "
                     f"Also reserves {project.needs_resources} Resources if not already reserved. Other queued projects are kept.","Buy",buy)

    def show_production_info(self,identifier):
        if self.dialog or self.screen!="production" or self.game.selected_planet is None:
            return
        planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
        if identifier=="trade_goods":
            from .production import TRADE_GOODS_PERCENT
            body=(f"Converts {TRADE_GOODS_PERCENT}% of this colony's industry into credits, then applies local credit strain "
                  f"and rounds down. Current income: +{self.game.trade_goods_income(planet)} CR / turn. "
                  "Queued projects keep their progress while Trade Goods is active. "
                  "Add a project or select a queued project to resume construction.")
            self.show_resource_detail("Trade Goods",body,self.focus)
            self.dialog["production_info"]=identifier
        elif identifier in BUILDINGS:
            from .building_info import describe_project
            info=describe_project(self.game,planet,identifier)
            self.dialog={"building_info":info,"info_page":0,"return_focus":self.focus}
            self.focus="dialog_close"
            self.buttons=[]
            self.pressed=None
        elif identifier in SHIP_TYPES or self.game.design_for(identifier):
            spec=self.game.project_spec(identifier)
            self.show_resource_detail(spec.name,production_ship_detail(self.game,identifier,spec),self.focus)
            self.dialog["production_info"]=identifier
        else:
            return
        self.keyboard_mode=True

    def show_building_info(self,key):
        from .building_info import describe
        if self.dialog or self.screen!="planet" or self.game.selected_planet is None:
            return
        game=self.game
        home=self.selected_habitat()
        system=game.known_system(game.selected_system)
        if not home and system is None:
            return
        planet=home.habitat if home else system.worlds[game.selected_planet]
        info=describe(game,game.selected_system,planet,key,
                      live=bool(home) or game.system_visible(game.selected_system))
        if info is None:
            return
        self.dialog={"building_info":info,"info_page":0,"return_focus":self.focus}
        self.focus="dialog_close"
        self.keyboard_mode=True
        self.pressed=None
        self.buttons=[]

    def inspect_surface_building(self,index):
        planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
        if not 0 <= index < planet.building_capacity:
            return
        if planet.owner==PLAYER and not self.game.is_observer and index<len(planet.buildings) and planet.buildings[index]=="space_hub":
            self.open_specialists()
            return
        if planet.habitat and planet.owner==PLAYER and not self.game.is_observer and index>=planet.used_slots:
            self.open_production()
            return
        self.colony_slot=index
        self.go("colony")
        self.focus=f"colony_slot_{index}"

    def queue_building(self,building_id):
        try:
            self.game.queue_building(self.game.selected_system,self.game.selected_planet,building_id)
            planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
            self.colony_slot=planet.used_slots-1
            if self.save_game(autosave=True):
                self.toast(f"{display_name(BUILDINGS[building_id], planet.habitat)} queued · {planet.construction_queue[-1].resource_cost} RES on start")
        except RuleError as exc:
            self.toast(exc,True)

    def cancel_construction(self,index):
        try:
            refund=self.game.cancel_construction(self.game.selected_system,self.game.selected_planet,index)
            self.colony_slot=None
            if self.save_game(autosave=True):
                self.toast(f"Project cancelled · {refund} refunded")
        except RuleError as exc:
            self.toast(exc,True)

    def toggle_building(self,index):
        try:
            self.game.toggle_building(self.game.selected_system,self.game.selected_planet,index)
            if self.save_game(autosave=True):
                self.toast("Power allocation updated · Credit maintenance still applies")
        except RuleError as exc:
            self.toast(exc,True)

    def demolish_request(self,index):
        system_id,planet_id=self.game.selected_system,self.game.selected_planet
        planet=self.game.planet_at(system_id,planet_id)
        if not 0 <= index < len(planet.buildings):
            return
        name=display_name(BUILDINGS[planet.buildings[index]], planet.habitat)
        verb="Dismantle" if planet.habitat else "Demolish"
        def remove():
            try:
                self.game.demolish_building(system_id,planet_id,index)
                self.colony_slot=None
                if self.save_game(autosave=True):
                    self.toast(f"{name} {'dismantled' if planet.habitat else 'demolished'} · One slot is now available")
            except RuleError as exc:
                self.toast(exc,True)
        self.confirm(f"{verb} {name.lower()}?", "Its output will stop immediately and its slot will become available. Construction costs are not refunded.",
                     verb,remove)

    def to_menu(self):
        if self.save_game(autosave=True):
            self.go("menu")
        else:
            self.confirm("Could not save", "You can stay here and try again, or return to the menu. Your campaign remains in memory.",
                         "Return to menu",lambda:self.go("menu"))

    def show_resource_detail(self,title,body,return_focus):
        self.dialog={"title":title,"body":body,"return_focus":return_focus}
        self.focus="dialog_cancel"
        self.buttons=[]
        self.pressed=None

    def confirm(self,title,body,label,action):
        self.dialog={"title":title,"body":body,"label":label,"action":action}
        self.focus="dialog_cancel"
        self.keyboard_mode=True
        self.buttons=[]
        self.field=None
        pg.key.stop_text_input()

    def inspect_ship(self, ship_id):
        if self.dialog or self.screen != "combat" or not self.game.combat.ship(ship_id):
            return
        self.dialog = {"combat_ship_info": ship_id, "inspection_tab": "weapons", "inspection_page": 0,
                       "return_focus": self.focus}
        self.focus, self.pressed = "dialog_close", None
        self.buttons = []
        self.combat_last_update = self.time

    def inspect_tab(self, tab):
        self.dialog.update(inspection_tab=tab, inspection_page=0)

    def inspect_page(self, delta):
        self.dialog["inspection_page"] = max(0, self.dialog["inspection_page"]+delta)

    def cancel_dialog(self):
        if self.dialog and self.screen=="combat":
            self.combat_last_update=self.time
            self.combat_ai_due=self.time+.4
        focus=self.dialog.get("return_focus") if self.dialog else None
        self.dialog=None
        self.buttons=[]
        self.focus=focus

    def accept_dialog(self):
        action=self.dialog["action"]
        self.cancel_dialog()
        action()

    def quit_request(self):
        message=("Your current campaign will be autosaved before the game closes." if self.settings["autosave"] else
                 "Autosave is off. Only progress saved with F5 / Save game will be kept.") if self.game else (
                 "You can return whenever you are ready to begin your expedition.")
        self.confirm("Leave the stars?",message,"Quit game",self.quit_saved)

    def quit_saved(self):
        if not self.save_game(autosave=True):
            self.confirm("Save failed", "The latest progress could not be written. Cancel to keep playing or exit without saving.",
                         "Exit without saving",self.quit_now)
        else:
            self.quit_now()

    def quit_now(self):
        self.audio.close()
        self.running=False

    def logical_pos(self,pos):
        if not self.viewport.collidepoint(pos):
            return (-1,-1)
        return self.canvas.logical_point((pos[0]-self.viewport.x, pos[1]-self.viewport.y))

    def window_pos(self,pos):
        x,y=self.canvas.point(pos)
        return self.viewport.x+x,self.viewport.y+y

    def activate(self,button):
        if not button.enabled:
            return
        self.click_sound()
        button.action()

    def handle_event(self,event):
        """Return True when the next input can reuse the current hit targets."""
        if self.system_zoom:
            if not self.system_zoom.active(self) or event.type in (pg.WINDOWFOCUSLOST,pg.QUIT,pg.WINDOWSIZECHANGED):
                self.cancel_system_zoom()
            elif event.type in TURN_INPUT_EVENTS:
                # A skip must never activate the hidden planet or End turn button.
                self.cancel_system_zoom()
                self.pressed=None
                if event.type!=pg.KEYDOWN or event.key!=pg.K_F11:
                    return
        if self.dialog and "cinematic" in self.dialog and event.type == pg.KEYDOWN:
            if event.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_ESCAPE, pg.K_SPACE):
                if not getattr(event, "repeat", False):
                    cinematic_events.dismiss(self)
                return
        if self.turn_busy and event.type in TURN_INPUT_EVENTS:
            return
        if self.last_production_click and (event.type in (pg.KEYDOWN,pg.MOUSEWHEEL,pg.WINDOWFOCUSLOST) or
                event.type in (pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP) and event.button!=1):
            self.last_production_click=None
        if (event.type in (pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP,pg.MOUSEMOTION) and
                getattr(self,'_rendered_window_size',None) != self.window.get_size()):
            self.render()
            self.present()
        if self.orbit_inspection is not None:
            if event.type in (pg.WINDOWFOCUSLOST, pg.WINDOWSIZECHANGED, pg.QUIT, pg.KEYDOWN,
                              pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
                self.orbit_inspection=None
                self.pressed=None
                if event.type in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP) or (
                        event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE):
                    return
            elif event.type in (pg.MOUSEMOTION, pg.MOUSEWHEEL):
                return
        if self.display_view.handle_event(event,self):
            return
        if handle_empire_input(self,event):
            return
        if event.type==pg.QUIT:
            self.quit_request()
            return
        if hotseat_view.handle_key(self, event):
            return
        if self.screen=="splash" and not self.dialog:
            if event.type==pg.KEYDOWN:
                if event.key==pg.K_F11:
                    self.toggle_setting("fullscreen")
                else:
                    self.go("menu")
                return
            if event.type==pg.MOUSEBUTTONDOWN and event.button==1:
                self.go("menu")
                return
        if event.type==pg.WINDOWFOCUSLOST:
            self.pressed=None
        if (self.screen=="menu" and not self.dialog and
                event.type in (pg.MOUSEMOTION,pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP)):
            # Several pointer events can arrive between frames, including a move off a button.
            point=self.logical_pos(event.pos)
            for button in self.buttons:
                if button.enabled and button.rect.collidepoint(point):
                    self.focus=self.menu_focus=button.key
                    break
        if event.type==pg.MOUSEMOTION:
            self.mouse=self.logical_pos(event.pos)
            self.keyboard_mode=False
        if combat_camera.handle_input(self,event):
            return
        if handle_map_input(self,event,self.map_rect):
            return
        from .surface_construction import handle_input as handle_surface_construction
        if handle_surface_construction(self,event):
            return
        if (event.type==pg.MOUSEBUTTONDOWN and event.button==3 and self.screen=="system"
                and not self.dialog and self.settings["living_environments"]
                and self.settings["animated_background"] and self.solar_layout
                and self.game.system_visible(self.game.selected_system)):
            pos=self.logical_pos(event.pos)
            target=next((b for b in reversed(self.buttons) if b.enabled and b.rect.collidepoint(pos)),None)
            if target and target.key.startswith("world_"):
                self.pressed=None
                self.orbit_inspection=(int(target.key[6:]),self.time)
                return
        if event.type==pg.MOUSEBUTTONUP and event.button==3:
            self.mouse=self.logical_pos(event.pos)
            self.pressed=None
            if self.dialog:
                if "ship_info" in self.dialog or "technology" in self.dialog or "designer_info" in self.dialog or "output_breakdown" in self.dialog or "building_info" in self.dialog or "production_info" in self.dialog or "population_info" in self.dialog or "strain_info" in self.dialog or "alignment_info" in self.dialog or 'diplomatic_affairs' in self.dialog:
                    self.cancel_dialog()
            else:
                if self.on_galaxy_chart() and self.fleet_popup:
                    from .ship_info import open_at
                    if open_at(self,self.mouse):
                        return
                if self.screen=="production":
                    identifier=self.production_card_at(self.mouse) or next(
                        (item for item,rect in reversed(self.production_info_regions) if rect.collidepoint(self.mouse)),None)
                    if identifier:
                        self.show_production_info(identifier)
                        return
                if self.screen=="planet":
                    if any(b.key=="planet_strain" and b.rect.collidepoint(self.mouse) for b in self.buttons):
                        self.show_strain_info()
                        return
                    if any(b.key=="population_info" and b.rect.collidepoint(self.mouse) for b in self.buttons):
                        self.show_population_info()
                        return
                    building=next((b for b in reversed(self.buttons)
                                   if b.key.startswith(("surface_","mothership_module_"))
                                   and b.rect.collidepoint(self.mouse)),None)
                    if building:
                        self.show_building_info(building.key)
                        return
                    from .production_breakdown import ROLES, KINDS
                    if self.game.selected_planet is None or not (self.selected_habitat() or self.game.system_visible(self.game.selected_system)):
                        return
                    planet=self.game.planet_at(self.game.selected_system,self.game.selected_planet)
                    if self.campaign_page and self.campaign_page.side:
                        hit=next((b.key for b in self.buttons if b.key.startswith(('worker_','local_')) and b.rect.collidepoint(self.mouse)),None)
                        kind = None
                        if hit:
                            kind = hit[6:] if hit.startswith('local_') else ROLES[hit[7:]]
                    else:
                        row_right=worker_area_right(planet)
                        kind=next((value for role,value in ROLES.items() if worker_row_rect(role,row_right).collidepoint(self.mouse)),None)
                        if kind is None:
                            kind=next((value for i,value in enumerate(KINDS) if pg.Rect(302+i*124,86,120,57).collidepoint(self.mouse)),None)
                    if kind:
                        self.show_output_breakdown(kind)
                        return
                module=next((m for m,r in reversed(self.module_regions) if r.collidepoint(self.mouse)),None) if self.screen=="designer" else None
                if module:
                    self.show_designer_info(module=module)
                else:
                    identifier=next((t for t,r in reversed(self.technology_regions) if r.collidepoint(self.mouse)),None)
                    if identifier:
                        self.show_technology_info(identifier)
            return
        if event.type in (pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP) and event.button==1:
            self.mouse=self.logical_pos(event.pos)
            self.keyboard_mode=False
            hovered=next((b for b in reversed(self.buttons) if b.enabled and b.rect.collidepoint(self.mouse)),None)
            if (hovered and not self.dialog and self.on_galaxy_chart() and clean_map(self)
                    and hovered.key.startswith(("star_", "map_fleet_"))):
                # A departure stays close to its star. Overlapping generous hit
                # boxes must not prevent selecting the star or the parked fleet.
                objects=(b for b in self.buttons if b.enabled
                         and b.key.startswith(("star_", "map_fleet_"))
                         and b.rect.collidepoint(self.mouse))
                hovered=min(objects, key=lambda b: (b.rect.centerx-self.mouse[0])**2
                            +(b.rect.centery-self.mouse[1])**2)
            card=self.production_card_at(self.mouse) if self.screen=="production" and not self.dialog else None
            target=hovered.key if hovered else card
            if event.type==pg.MOUSEBUTTONDOWN:
                self.pressed=target
                if hovered is None:
                    if self.screen=="galaxy" and self.fleet_popup and not self.dialog:
                        self.close_fleet_popup()
                    self.field=None
                    pg.key.stop_text_input()
            else:
                pressed=self.pressed
                self.pressed=None
                if card and target==pressed and (not hovered or hovered.key=="production_build_"+card):
                    self.click_production_card(card,event,on_button=hovered is not None)
                else:
                    self.last_production_click=None
                    if hovered and hovered.key==pressed:
                        self.activate(hovered)
        if event.type==pg.MOUSEWHEEL and self.screen=="load" and not self.dialog:
            self.change_load_page(-1 if event.y>0 else 1)
        if event.type==pg.MOUSEWHEEL and self.screen in ("fleets","shipyard") and not self.dialog and event.y:
            change=self.change_fleet_page if self.screen=="fleets" else self.change_shipyard_page
            change(-1 if event.y>0 else 1)
        if event.type==pg.MOUSEWHEEL and self.screen=="fleet" and not self.dialog and event.y:
            self.change_manifest_page(-1 if event.y>0 else 1)
        if (event.type==pg.MOUSEWHEEL and self.on_galaxy_chart() and self.fleet_popup and not self.dialog and event.y
                and self.fleet_popup_rect and self.fleet_popup_rect.collidepoint(self.mouse)):
            self.change_manifest_page(-1 if event.y>0 else 1)
        elif (event.type==pg.MOUSEWHEEL and self.on_galaxy_chart() and not self.fleet_popup and not self.dialog and event.y
              and not self.map_order_ids and self.sensor_contact_id is None and self.route_ship_id is None and self.galaxy_layout.inspector
              and self.galaxy_layout.inspector.collidepoint(self.mouse)):
            self.change_galaxy_planet_page(-1 if event.y>0 else 1)
        if event.type==pg.MOUSEWHEEL and self.screen=="exploration" and not self.dialog and event.y:
            self.change_exploration_page(-1 if event.y>0 else 1)
        if event.type==pg.MOUSEWHEEL and self.screen=="observer" and not self.dialog and event.y:
            self.change_observer_page(-1 if event.y>0 else 1)
        if event.type==pg.MOUSEWHEEL and self.screen=="info" and not self.dialog and event.y:
            if INDEX_RECT.collidepoint(self.mouse):
                self.change_info_page(-1 if event.y>0 else 1)
            else:
                scroll_article(self,-event.y*72)
        if event.type==pg.TEXTINPUT and self.field and not self.dialog:
            current=getattr(self,self.field)
            if self.select_all:
                current=""
                self.select_all=False
            incoming="".join(c for c in event.text if c.isprintable())
            if self.field=="seed":
                incoming="".join(c for c in incoming if c in "0123456789")
            setattr(self,self.field,(current+incoming)[:9 if self.field=="seed" else 28])
        if event.type!=pg.KEYDOWN:
            # Drags and scrollbars have already been handled above. A plain
            # galaxy hover or left press changes highlighting until release.
            pointer_only = event.type == pg.MOUSEMOTION or (
                event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and self.pressed is not None)
            return (pointer_only and self.screen == "galaxy" and not self.dialog and not self.fleet_popup
                    and not self.map_order_ids and self.route_ship_id is None)
        if self.screen=="ground" and self.ground_replay and not self.dialog:
            playback=self.ground_replay
            if playback.log_open and event.key==pg.K_ESCAPE:
                playback.log_open=False
                return
            if not playback.finished and event.key in (pg.K_SPACE,pg.K_ESCAPE):
                playback.skip()
                return
        if event.key==pg.K_F11 and not self.dialog:
            self.toggle_setting("fullscreen")
            return
        if event.key==pg.K_F1 and not self.dialog:
            self.open_info()
            return
        if event.key==pg.K_ESCAPE:
            if self.dialog:
                self.cancel_dialog()
            elif self.field:
                self.field=None
                pg.key.stop_text_input()
            elif self.screen=="info":
                self.close_info()
            elif self.screen=="contact":
                self.finish_contact()
            elif self.screen=="galaxy":
                if self.sensor_contact_id is not None:
                    self.close_sensor_contact()
                elif self.fleet_popup or self.map_order_ids:
                    self.cancel_map_order()
                else:
                    self.go("fleets") if self.route_ship_id is not None else self.pause()
            elif self.screen=="fleet":
                self.go("galaxy")
            elif self.screen=="designer":
                self.go(self.designer_return)
            elif self.screen in ("race_select", "setup") and self.local_setup:
                hotseat_view.previous(self)
            elif self.screen=="setup":
                self.go("race_select")
            elif self.screen=="exploration":
                self.close_exploration()
            elif self.screen=="news":
                self.go("galaxy")
            elif self.screen=="observer":
                self.go("galaxy")
            elif self.screen=="system":
                self.go("galaxy")
            elif self.screen in ("megastructure","hyperlane","encounters"):
                self.go("system")
            elif self.screen=="planet":
                if self.worker_source:
                    self.clear_worker_selection()
                else:
                    self.close_planet()
            elif self.screen in ("colony","shipyard","production"):
                self.go("planet")
            elif self.screen=="fleets":
                self.close_fleets()
            elif self.screen=="empire":
                self.close_empire()
            elif self.screen=="rival":
                self.go(self.rival_return)
            elif self.screen=="diplomacy":
                self.close_diplomacy()
            elif self.screen=="statistics":
                self.close_statistics()
            elif self.screen=="specialists":
                self.close_specialists()
            elif self.screen=="research":
                self.close_research()
            elif self.screen=="objectives":
                self.close_objectives()
            elif self.screen=="result":
                self.to_menu()
            elif self.screen in ("combat","council"):
                self.pause()
            elif self.screen=="ground":
                self.close_ground()
            elif self.screen=="pause":
                self.resume()
            elif self.screen=="settings":
                self.back_from_settings()
            elif self.screen=="menu":
                self.quit_request()
            else:
                self.go("menu")
            return
        if self.field and not self.dialog:
            if event.key==pg.K_a and event.mod & (pg.KMOD_CTRL|pg.KMOD_META):
                self.select_all=True
            elif event.key==pg.K_BACKSPACE:
                value=getattr(self,self.field)
                setattr(self,self.field,"" if self.select_all else value[:-1])
                self.select_all=False
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):
                self.field=None
                pg.key.stop_text_input()
                return
            elif event.key==pg.K_TAB:
                self.focus=self.field
                self.field=None
                pg.key.stop_text_input()
            else:
                return
        enabled=[b for b in self.buttons if b.enabled]
        if event.key in (pg.K_TAB,pg.K_DOWN,pg.K_UP):
            if not enabled:
                return
            keys=[b.key for b in enabled]
            direction=-1 if event.key==pg.K_UP or (event.key==pg.K_TAB and event.mod & pg.KMOD_SHIFT) else 1
            index=keys.index(self.focus) if self.focus in keys else (-1 if direction>0 else 0)
            self.focus=keys[(index+direction)%len(keys)]
            self.keyboard_mode=True
        elif event.key in (pg.K_RETURN,pg.K_KP_ENTER,pg.K_SPACE):
            selected=next((b for b in enabled if b.key==self.focus),enabled[0] if enabled else None)
            if selected and not (selected.key=="end_turn" and getattr(event,"repeat",False)):
                self.activate(selected)
        elif event.key==pg.K_g and self.screen in GAME_SCREENS and not self.dialog:
            from .campaign_navigation import return_to_galaxy
            if not getattr(self, 'combat_simulator', False):
                return_to_galaxy(self)
        elif self.screen=="info" and not self.dialog:
            if event.key in (pg.K_LEFT,pg.K_RIGHT):
                self.change_info_page(1 if event.key==pg.K_RIGHT else -1)
            elif event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                height=article_body_rect(selected_article(self)).h
                scroll_article(self,(height-24)*(1 if event.key==pg.K_PAGEDOWN else -1))
        elif self.screen in ("combat","ground","result","contact","council") and not self.dialog:
            if event.key==pg.K_F5:
                self.save_game()
            elif self.screen=="result" and event.key==pg.K_n:
                self.open_news()
            elif self.screen=="combat":
                if event.key==pg.K_a:
                    self.toggle_combat_auto()
                elif event.key==pg.K_e:
                    self.combat_action("end_turn")
                elif event.key==pg.K_n:
                    self.next_combat_ship()
                elif event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                    self.pan_combat(-3 if event.key==pg.K_PAGEUP else 3)
        elif self.screen in GAME_SCREENS and not self.dialog:
            if (self.screen=="galaxy" and self.fleet_popup and event.mod & (pg.KMOD_CTRL|pg.KMOD_META)
                    and event.key in (pg.K_a,pg.K_d)):
                if self.game.strategy_error(PLAYER) is None:
                    self.select_fleet_ships(event.key==pg.K_a)
            elif event.key==pg.K_F5:
                self.save_game()
            elif event.key==pg.K_e:
                if not getattr(event,"repeat",False):
                    self.advance_turn()
            elif event.key==pg.K_p:
                self.pause()
            elif event.key==pg.K_s and self.on_galaxy_chart():
                self.toggle_sensors()
            elif event.key==pg.K_i:
                self.open_empire()
            elif event.key==pg.K_f:
                self.open_fleets()
            elif event.key==pg.K_d:
                self.close_statistics() if self.screen=="statistics" else self.open_diplomacy()
            elif event.key==pg.K_r:
                self.open_research()
            elif event.key==pg.K_v:
                self.open_objectives()
            elif event.key==pg.K_x:
                self.open_exploration()
            elif event.key==pg.K_n:
                self.open_news()
            elif self.screen=="news" and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.change_news_page(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="observer" and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.change_observer_page(1 if event.key==pg.K_PAGEDOWN else -1)
            elif (self.on_galaxy_chart() and not self.inspector_collapsed and not self.fleet_popup and not self.map_order_ids
                  and self.sensor_contact_id is None and self.route_ship_id is None and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN)):
                self.change_galaxy_planet_page(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="designer" and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.design_module_page_change(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen in ("fleets","shipyard") and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                change=self.change_fleet_page if self.screen=="fleets" else self.change_shipyard_page
                change(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="fleet" and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.change_manifest_page(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="galaxy" and self.fleet_popup and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.change_manifest_page(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="exploration" and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.change_exploration_page(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="production" and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.change_production_page(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="research" and event.key in (pg.K_PAGEUP,pg.K_PAGEDOWN):
                self.change_research_tier(1 if event.key==pg.K_PAGEDOWN else -1)
            elif self.screen=="planet" and self.worker_source and event.key in (pg.K_LEFT,pg.K_RIGHT):
                self.adjust_worker_selection(1 if event.key==pg.K_RIGHT else -1)
            elif event.key in (pg.K_LEFT,pg.K_RIGHT):
                delta=1 if event.key==pg.K_RIGHT else -1
                if self.screen=="galaxy":
                    self.cycle_system(delta)
                elif self.screen=="fleets":
                    self.change_fleet_page(delta)
                elif self.screen=="fleet":
                    self.change_manifest_page(delta)
                elif self.screen=="exploration":
                    self.change_exploration_page(delta)
                elif self.screen=="rival":
                    self.change_rival_page(delta)
                elif self.screen=="research":
                    if self.research_mode == 'improvements':
                        from .improvements import available_targets
                        targets=available_targets(self.game.technology)
                        if targets:
                            self.select_improvement(targets[(targets.index(self.improvement_module)+delta)%len(targets)])
                    else:
                        branches=tuple(BRANCHES)
                        self.select_research_branch(branches[(branches.index(self.research_branch)+delta)%len(branches)])
                elif self.screen in ("system","planet","colony","shipyard"):
                    self.cycle_planet(delta)

    def is_active(self,button):
        if self.dialog and not button.key.startswith("dialog_"):
            return False
        if self.screen=="menu" and not self.dialog:
            return self.focus==button.key
        return ((self.keyboard_mode and self.focus==button.key) or
                (not self.keyboard_mode and button.rect.collidepoint(self.mouse)))

    def button(self,key,label,rect,action,style="normal",subtitle="",enabled=True,*,icon="",shortcut="",badge=""):
        b=Button(key,label,pg.Rect(rect),action,subtitle,style,enabled,icon,shortcut,badge)
        self.buttons.append(b)
        active=self.is_active(b)
        if self.campaign_page and self.screen!='pause' and not key.startswith('dialog_'):
            if style=='command_dock':
                active=active or key=='open_'+campaign_ui.ACTIVE.get(self.screen,self.screen)
                style='chart_dock'
            elif style=='command_primary':
                style='chart_primary'
        if (self.on_galaxy_chart() or (self.solar_layout and self.screen=="system")) and not key.startswith("dialog_"):
            style={"command_dock":"chart_dock", "command_primary":"chart_primary",
                   "command":"chart_action", "tab":"console_tool", "tab_active":"console_active",
                   "normal":"console_tool", "primary":"console_active"}.get(style,style)
        if style.startswith("chart_"):
            from .galaxy_chrome import draw_button
            draw_button(b if b.style==style else replace(b,style=style), self.canvas, active, active and self.pressed==key)
        elif style in ("title_primary", "title_menu", "title_link"):
            from .title_screen import draw_title_button
            draw_title_button(b, self.canvas, active, active and self.pressed==key)
        else:
            replace(b,style=style).draw(self.canvas,active,active and self.pressed==key)
        return b

    def chrome(self,section="COMMAND",back=None):
        if self.campaign_page:
            if self.campaign_page.layout:
                campaign_ui.section_title(self,section)
            return
        plaque=pg.Rect(58,28,318,72)
        panel(self.canvas,plaque)
        draw_game_brand(self.canvas,plaque,section)
        if self.screen in GAME_SCREENS and self.screen not in ("empire","combat","ground","result","council"):
            self.button("open_empire","Empire",(998,31,179,64),self.open_empire,"command",icon="empire",shortcut="I")
        if self.screen in GAME_SCREENS and self.screen not in ("fleets","combat","ground","result","council"):
            self.button("open_fleets","Fleets",(807,31,177,64),self.open_fleets,"command",icon="fleets",shortcut="F")
        if self.screen in GAME_SCREENS and self.screen not in ("diplomacy","combat","ground","result","council"):
            self.button("open_diplomacy","Diplomacy",(590,31,203,64),self.open_diplomacy,"command",icon="diplomacy",shortcut="D")
        if self.screen in GAME_SCREENS and self.screen not in ("research","combat","ground","result","council"):
            self.button("open_research","Research",(395,31,181,64),self.open_research,"command",icon="research",shortcut="R")
        if self.screen in GAME_SCREENS and self.screen not in ("combat","ground","result","council"):
            self.button("open_objectives","Objectives",(1191,31,185,64),self.open_objectives,"command",icon="objectives",shortcut="V")
        else:
            build = f"VERSION  /  {__version__}" if self.screen=="about" else f"PROTOTYPE  /  {__version__.rsplit('.',1)[0]}"
            text(self.canvas,build,(1376,58),11,MUTED,"mono",right=True)
        pg.draw.line(self.canvas,LINE,(64,107),(1376,107))
        if back:
            self.button("back","←  Back",(62,126,118,46),back,"ghost")

    def draw_splash(self):
        self.brand.draw_splash(self.canvas,self.time-self.splash_started,self.settings["animated_background"])

    def draw_hotseat_handoff(self):
        hotseat_view.draw_handoff(self)

    def draw_hotseat_processing(self):
        self.draw_turn_progress()

    def draw_menu(self):
        draw_menu(self)

    def heading(self,kicker,title,description):
        text(self.canvas,kicker,(256,174),11,GOLD,"mono",2)
        text(self.canvas,title,(252,201),42,INK,"title")
        text(self.canvas,description,(256,262),16,MUTED)

    def input_box(self,key,label,value,rect,placeholder):
        r=pg.Rect(rect)
        text(self.canvas,label,(r.x,r.y-31),12,MUTED,"mono",1)
        b=self.button(key,"",r,lambda:self.edit_field(key))
        if self.field==key:
            pg.draw.rect(self.canvas,GOLD,r,1)
            if self.select_all and value:
                pg.draw.rect(self.canvas,(46,72,85),(r.x+16,r.y+13,min(r.w-32,font(20).size(value)[0]+3),29))
        shown=value if value else placeholder
        text(self.canvas,shorten(shown,r.w-46,20),(r.x+18,r.y+15),20,INK if value else FAINT)
        if self.field==key and not self.select_all and self.time%1 < .55:
            x=r.x+18+font(20).size(shorten(value,r.w-46,20))[0]
            pg.draw.line(self.canvas,GOLD,(x,r.y+14),(x,r.y+40))

    def choose_size(self,size):
        self.size=size
        self.field=None
        pg.key.stop_text_input()

    def choose_race(self,race_id):
        if self.local_setup and self.local_setup.picking_second and race_id in (self.local_setup.first, "observer"):
            return
        if not self.local_setup and self.empire==RACES[self.race_id].default_empire:
            self.empire=RACES[race_id].default_empire
        self.race_id=race_id
        if self.rival_count!="all":
            self.rival_count=min(max_rivals(race_id), max(3,self.rival_count) if race_id=="observer" else self.rival_count)
        self.field=None
        pg.key.stop_text_input()

    def choose_rival_count(self,count):
        self.rival_count=count
        self.field=None
        pg.key.stop_text_input()

    def draw_setup(self):
        draw_setup(self)

    def draw_race_select(self):
        draw_race_select(self)

    def change_load_page(self,delta):
        pages=max(1,(len(self.load_rows)+3)//4)
        self.load_page=max(0,min(pages-1,self.load_page+delta))
        self.focus=None

    def draw_load(self):
        self.chrome("CAMPAIGN ARCHIVE",lambda:self.go("menu"))
        self.heading("02  /  RETURN TO THE STARS","Load a campaign.","Your autosave and manual snapshots appear here.")
        if not self.load_rows:
            panel(self.canvas,(256,334,928,354))
            emblem(self.canvas,720,421,1.3)
            text(self.canvas,"Your story is still unwritten.",(511,490),25,INK,"title")
            text(self.canvas,"Begin a new expedition to create your first save.",(498,540),15,MUTED)
            self.button("empty_new","Start a new game",(548,594,345,60),lambda:self.go("race_select"),"primary")
            return
        for i,row in enumerate(self.load_rows[self.load_page*4:self.load_page*4+4]):
            y=325+i*108
            r=pg.Rect(256,y,928,96)
            if "error" in row:
                panel(self.canvas,r)
                text(self.canvas,"Unavailable save",(280,y+15),20,RED)
                text(self.canvas,shorten(row["error"],780,14),(280,y+54),14,MUTED)
                continue
            state,meta=row["state"],row["meta"]
            self.button("load_"+str(i),"",r,lambda p=row["path"]:self.load_game(p))
            label="AUTOSAVE" if meta.get("autosave") else "MANUAL SAVE"
            if state.hotseat:
                label += "  ·  LOCAL HOT SEAT"
            text(self.canvas,label,(279,y+17),9,GOLD,"mono",1)
            text(self.canvas,shorten(state.empire_name,435,22),(279,y+39),22,INK)
            stamp=datetime.fromisoformat(meta["saved_at"]).astimezone().strftime("%d %b %Y  %H:%M")
            text(self.canvas,f"TURN {state.turn}   ·   {state.year}",(825,y+21),12,CYAN,"mono")
            text(self.canvas,f"{len(state.systems)} systems   ·   {stamp}",(825,y+52),11,MUTED)
            arrow(self.canvas,(1150,y+47))
        pages=max(1,(len(self.load_rows)+3)//4)
        text(self.canvas,f"PAGE {self.load_page+1} / {pages}",(640,792),11,MUTED,"mono",1)
        self.button("prev","← Previous",(256,776,175,48),lambda:self.change_load_page(-1),enabled=self.load_page>0)
        self.button("next","Next →",(1009,776,175,48),lambda:self.change_load_page(1),enabled=self.load_page<pages-1)

    def draw_settings(self):
        draw_settings(self)

    def map_pos(self,x,y):
        return self.map_camera.position(x,y,self.map_rect)

    def star_pos(self,system):
        return self.map_pos(system.x,system.y)

    def map_systems(self):
        return [system for system in black_holes.chart_systems(self.game) if self.map_rect.collidepoint(self.star_pos(system))]

    def map_button(self,key,rect,action):
        rect=pg.Rect(rect).clip(self.map_rect)
        if rect.w and rect.h:
            return self.button(key,"",rect,action,"hotspot")

    def atlas_star_button(self,system_id,center,selected):
        # Retain the rectangular hit target, but keep the compass clear on hover.
        radius=star_hit_radius(self.map_camera.zoom)
        rect=pg.Rect(0,0,radius*2,radius*2)
        rect.center=center
        target=Button(f"star_{system_id}","",rect.clip(self.map_rect),
                      lambda:self.select_star(system_id),style="hotspot")
        self.buttons.append(target)
        if not selected and self.is_active(target):
            pg.draw.circle(self.canvas,GOLD,center,radius-2,1)

    def zoom_map(self,steps,anchor=None):
        self.map_camera.zoom_at(steps,self.map_rect.center if anchor is None else anchor,self.map_rect)
        self.pressed=None

    def fit_map(self):
        self.map_camera.reset()
        clear_gesture(self)
        self.pressed=None

    def center_map(self):
        star=self.game.systems[self.game.selected_system]
        if black_holes.charted(self.game,star):
            self.map_camera.center_on(star.x,star.y,self.map_rect)
        self.pressed=None

    def ensure_map_system(self,system_id):
        star=self.game.systems[system_id]
        if black_holes.charted(self.game,star) and not self.map_rect.inflate(-120,-120).collidepoint(self.star_pos(star)):
            self.map_camera.center_on(star.x,star.y,self.map_rect)

    def draw_galaxy(self):
        state=self.game
        if state is None:
            self.go("menu")
            return
        style=map_style(self)
        compact=clean_map(self)
        hover=(draw_observer_header if state.is_observer else draw_galaxy_header)(self)
        animated=self.settings["animated_background"]
        draw_galaxy_background(self.canvas,self.map_rect,self.settings["galaxy_background"],
                               self.map_camera,atlas=compact,time=self.time if animated else 0)
        old_clip=self.canvas.get_clip()
        self.canvas.set_clip(self.map_rect)
        draw_coverage(self,self.map_rect)
        draw_fuel_range(self,self.map_rect)
        draw_network(self,self.map_rect)
        draw_clean_fleet_routes(self,self.map_rect)
        if compact:
            draw_fleet_exhaust(self,self.map_rect)
        labels=star_label_rects(self,self.map_rect)
        moving=ordered_ships(self)
        preview=self.fleet_route_target() if self.map_order_ids or (compact and self.route_ship_id is not None) else state.selected_system
        for star in self.map_systems():
            x,y=self.star_pos(star)
            selected=star.id==preview
            if star.kind==black_holes.KIND:
                black_hole_view.draw_marker(self,star,selected)
                if label:=labels.get(star.id):
                    if not compact and abs(label.x-(x+34))+abs(label.y-(y-9))>12:
                        tip=(min(max(int(x),label.left),label.right),min(max(int(y),label.top),label.bottom))
                        pg.draw.line(self.canvas,LINE,(int(x),int(y)),tip)
                    draw_system_label(self.canvas,state,star,label.topleft,selected,self.settings["galaxy_palette"],style)
                continue
            known=state.known_system(star.id)
            selection_color=None
            if selected:
                ordering=bool(self.map_order_ids or self.route_ship_id is not None)
                queued=next((s for s in state.ships if s.id in self.map_order_ids and s.departure_pending and s.destination==star.id),None)
                selection_color=RED if ordering and not queued and not state.can_reach(star.id, ships=moving) else GOLD
            base_owner=next((p.outpost_owner for p in known.worlds if p.outpost_owner),None) if known else None
            owner_colors=()
            if compact:
                owner_colors=tuple(self.empire_color(owner) for owner in known_owners(state,star))
                draw_atlas_star(self.canvas,(x,y),STAR_COLORS[star.kind],known is not None,
                                owner_colors,selection_color,self.empire_color(base_owner) if base_owner else None,
                                zoom=self.map_camera.zoom,time=self.time,star_id=star.id,
                                animated=animated)
            else:
                color=STAR_COLORS[star.kind] if known else tuple(c//3 for c in STAR_COLORS[star.kind])
                pg.draw.circle(self.canvas,tuple(c//8 for c in color),(int(x),int(y)),14)
                pg.draw.circle(self.canvas,tuple(c//3 for c in color),(int(x),int(y)),8)
                pg.draw.circle(self.canvas,color,(int(x),int(y)),4)
                pg.draw.circle(self.canvas,INK,(int(x),int(y)),1)
                if selected:
                    pg.draw.circle(self.canvas,selection_color,(int(x),int(y)),19,1)
                    for dx,dy in ((-25,0),(25,0),(0,-25),(0,25)):
                        pg.draw.circle(self.canvas,selection_color,(int(x+dx),int(y+dy)),1)
                owners={p.owner for p in known.worlds if p.colonized} if known else set()
                owners.update(s.owner for s in visible_at(state, star.id))
                if base_owner:
                    pg.draw.rect(self.canvas,self.empire_color(base_owner),(round(x)-5,round(y)+15,10,7),1)
                if PLAYER in owners:
                    pg.draw.circle(self.canvas,self.empire_color(PLAYER),(int(x),int(y)),11,2)
                for index,owner in enumerate(o for o in state.opponents if o in owners):
                    pg.draw.circle(self.canvas,self.empire_color(owner),(int(x),int(y)),(15 if PLAYER in owners else 11)+4*index,2)
            if label:=labels.get(star.id):
                if not compact and abs(label.x-(x+17))+abs(label.y-(y-9))>12:
                    tip=(min(max(int(x),label.left),label.right),min(max(int(y),label.top),label.bottom))
                    pg.draw.line(self.canvas,LINE,(int(x),int(y)),tip)
                draw_system_label(self.canvas,state,star,label.topleft,selected,self.settings["galaxy_palette"],
                                  style,occupied=bool(owner_colors))
            if compact:
                self.atlas_star_button(star.id,(int(x),int(y)),selected)
            else:
                self.map_button(f"star_{star.id}",(int(x)-18,int(y)-18,36,36),lambda s=star.id:self.select_star(s))
        draw_map_fleets(self,self.map_rect)
        draw_map_guardians(self,self.map_rect)
        draw_map_pirates(self,self.map_rect)
        if not state.is_observer and not self.fleet_popup and not self.map_order_ids and self.route_ship_id is None:
            draw_contacts(self,self.map_rect)
        self.canvas.set_clip(old_clip)
        draw_map_navigation(self)
        self.map_view_system=state.selected_system
        star=state.systems[preview]
        if self.galaxy_layout.inspector is not None:
            if self.fleet_popup:
                draw_fleet_popup(self,star)
            elif self.map_order_ids:
                draw_order_panel(self,star)
            elif self.sensor_contact_id is not None:
                draw_contact_panel(self)
            elif self.route_ship_id is not None:
                draw_system_intelligence(self,state.systems[state.selected_system])
            else:
                draw_system_panel(self,star)
        if self.show_map_order_strip():
            self.draw_map_order_strip(star,moving)
        draw_galaxy_commands(self)
        draw_resource_popup(self,hover)

    def draw_map_order_strip(self,preview,ships):
        state=self.game
        bar=self.galaxy_layout.order_strip
        from .galaxy_chrome import plate
        plate(self.canvas,bar,"tool")
        self.button("map_order_strip","",bar,lambda:None,"chart_region")
        close=pg.Rect(bar.right-92,bar.y+5,86,bar.h-10)
        single=self.route_ship_id is not None
        self.button("cancel_course" if single else "cancel_fleet_course","Cancel" if single else "Close",close,
                    (lambda:self.go("fleets")) if single else self.cancel_map_order,"chart_tool")
        available=close.left-bar.left-20
        if single:
            preview=state.systems[state.selected_system]
            ship=state.ship_at(self.route_ship_id)
            duration=state.travel_turns(state.systems[ship.system_id],preview,ships=[ship])
            send=pg.Rect(close.x-168,close.y,162,close.h)
            reachable=state.can_reach(preview.id,ships=[ship])
            label="Send · "+turn_label(duration) if duration else "At origin"
            if duration and not reachable:
                label="Out of fuel range"
            self.button("send_course",label,send,self.send_course,"command",
                        enabled=duration>0 and reachable,icon="course" if reachable else "")
            available=send.left-bar.left-20
        heading="Fleet inspection"
        detail="Show panel to inspect the ships."
        tint=MUTED
        if ships:
            keeping=ships[0].departure_pending and ships[0].destination==preview.id
            lane=ships[0].hyperlane if keeping else hyperlanes.connects(state,ships[0].system_id,preview.id)
            reach=state.fuel_range(ships=ships)
            speed=fleet_cruise_speed(state,ships)
            heading=(ships[0].name if single else f"{len(ships)} selected")+" · "+state.system_name(preview.id)
            detail=f"Range {reach} ly · Speed {speed:g} ly/turn"
            if lane:
                detail="Forgotten hyperlane · 1 turn"
            if not keeping and not state.can_reach(preview.id,ships=ships):
                distance=f"{state.supply_distance(preview.id):.1f} / {reach:g} ly from supply"
                detail=distance if single else "Out of fuel range · "+distance
                tint=RED
            elif black_holes.risk(state,preview.id):
                detail="Fatal approach · Arriving ships will be lost"
                tint=RED
            elif monsters.known_status(state,preview.id)=="alive":
                detail="Guardian at destination · "+monsters.at(state,preview.id).spec.name
                tint=RED
        text(self.canvas,shorten(heading,available,15),(bar.x+8,bar.y+2),15,INK)
        text(self.canvas,shorten(detail,available,14),(bar.x+8,bar.y+23),14,tint)

    def draw_pause(self):
        getattr(self,"draw_"+self.pause_return)()
        if self.campaign_page:
            campaign_ui.bars(self)
        self.backdrop.dim(self.canvas)
        self.buttons=[]
        self.canvas.text_regions=[]
        if self.pause_return in ("combat","ground","contact"):
            with campaign_ui.native_bars(self):
                self.draw_pause_panel()
        else:
            self.draw_pause_panel()

    def draw_pause_panel(self):
        visible=self.canvas.logical_rect(self.window.get_rect().move(-self.viewport.x,-self.viewport.y))
        left,top=(visible.centerx-261,max(0,visible.centery-244)) if self.canvas.layout is None else (459,218)
        panel(self.canvas,(left,top,522,487))
        text(self.canvas,"EXPEDITION PAUSED",(left+46,top+39),11,GOLD,"mono",2)
        text(self.canvas,"The stars can wait.",(left+43,top+72),34,INK,"title")
        self.button("resume","Resume campaign",(left+46,top+147,430,58),self.resume,"primary")
        self.button("save","Save game",(left+46,top+220,430,54),self.save_game)
        self.button("settings","Settings",(left+46,top+286,430,54),lambda:self.show_settings("pause"))
        if self.game.hotseat:
            self.button("main_menu","Main menu",(left+46,top+352,208,54),self.to_menu)
            self.button("hotseat_cover","Cover screen",(left+266,top+352,210,54),lambda:hotseat_view.cover(self))
        else:
            self.button("main_menu","Return to main menu",(left+46,top+352,430,54),self.to_menu)
        self.button("quit","Quit game",(left+46,top+419,430,45),self.quit_request,"ghost")

    def draw_system(self):
        draw_system(self)

    def draw_megastructure(self):
        draw_megastructure(self)

    def draw_encounters(self):
        draw_encounters(self)

    def open_encounters(self, system_id):
        self.game.selected_system=system_id
        self.game.selected_planet=None
        self.go("encounters")

    def draw_hyperlane(self):
        draw_hyperlane(self)

    def open_hyperlane(self, system_id):
        self.game.selected_system=system_id
        self.game.selected_planet=None
        self.go("hyperlane")

    def draw_planet(self):
        draw_planet_overview(self)

    def draw_production(self):
        draw_production(self)

    def draw_colony(self):
        draw_colony(self)

    def draw_empire(self):
        draw_empire(self)

    def draw_rival(self):
        draw_rival(self)

    def draw_diplomacy(self):
        draw_diplomacy(self)

    def draw_statistics(self):
        draw_statistics(self)

    def draw_specialists(self):
        draw_specialists(self)

    def draw_research(self):
        draw_research(self)

    def draw_shipyard(self):
        draw_shipyard(self)

    def draw_designer(self):
        draw_designer(self)

    def draw_fleets(self):
        draw_fleets(self)

    def draw_fleet(self):
        draw_fleet(self)

    def draw_exploration(self):
        draw_exploration(self)

    def draw_news(self):
        draw_news(self)

    def draw_info(self):
        draw_info(self)

    def draw_observer(self):
        draw_observer(self)

    def draw_combat(self):
        draw_combat(self)

    def draw_ground(self):
        draw_ground(self)

    def draw_objectives(self):
        draw_objectives(self)

    def draw_result(self):
        draw_result(self)

    def draw_about(self):
        self.chrome("ABOUT",lambda:self.go("menu"))
        self.heading(STUDIO_NAME.upper(),GAME_TITLE,
                     "Explore star systems, settle worlds and design ships for turn-based fleet battles.")
        panel(self.canvas,(256,335,928,407))
        text(self.canvas,"PATHS TO VICTORY",(282,364),11,GOLD,"mono",1)
        paragraph(self.canvas,"Win by conquest, earn the votes to lead the Galactic Council, or pursue your civilization's own goal. "
                  "As the Wanderers, you can win by discovering every forgotten hyperlane.",
                  (282,400),866,19,INK,30)
        text(self.canvas,"CREDITS",(282,530),11,GOLD,"mono",1)
        text(self.canvas,"Artwork generated with OpenAI tools · Procedural effects · DejaVu fonts · pygame-ce",(282,568),13,MUTED)
        text(self.canvas,"Music · Distant Stars by alexander_kies · Created with Suno",(282,601),13,MUTED)
        text(self.canvas,"Proprietary development license · Free personal playtesting and private mods",(282,666),13,INK)
        text(self.canvas,"Terms and notices · LICENSE · ASSET_LICENSE.md · THIRD_PARTY_NOTICES.md",(282,700),12,MUTED)
        text(self.canvas,"CONTROLS",(256,764),11,GOLD,"mono",1)
        text(self.canvas,"Mouse / Tab / ↑ ↓ + Enter    Esc: back or pause    F11: fullscreen",(256,795),15,INK)

    def draw_dialog(self):
        if "cinematic" in self.dialog:
            self.buttons = []
            cinematic_events.draw(self)
            return
        self.backdrop.dim(self.canvas)
        self.buttons=[]
        self.canvas.text_regions=[]
        if "combat_ship_info" in self.dialog:
            from .combat_inspector import draw
            draw(self)
            return
        if "ship_info" in self.dialog:
            from .ship_info import draw
            draw(self)
            return
        if "accession" in self.dialog:
            from .accession_view import draw
            draw(self)
            return
        if 'diplomatic_affairs' in self.dialog:
            from .diplomatic_affairs_view import draw
            draw(self)
            return
        if "alignment_info" in self.dialog:
            from .alignment_view import draw
            draw(self)
            return
        if "output_breakdown" in self.dialog:
            from .production_breakdown import draw
            draw(self)
            return
        if "population_info" in self.dialog:
            from .population_info import draw
            draw(self)
            return
        if "strain_info" in self.dialog:
            from .strain_info import draw
            draw(self)
            return
        if "building_info" in self.dialog:
            from .building_info import draw
            draw(self)
            return
        if "designer_info" in self.dialog:
            draw_designer_info(self)
            return
        if "technology" in self.dialog:
            draw_technology_info(self,self.dialog["technology"])
            return
        width,height=self.message_size(self.canvas.get_width())
        visible=self.canvas.logical_rect(self.window.get_rect().move(-self.viewport.x,-self.viewport.y))
        left=max(0,min(self.canvas.get_width()-width,visible.centerx-width//2))
        top=max(0,min(self.canvas.get_height()-height,visible.centery-height//2))
        panel(self.canvas,(left,top,width,height),PANEL,GOLD)
        text(self.canvas,shorten(self.dialog["title"],width-64,29,"title"),(left+32,top+31),29,INK,"title")
        paragraph(self.canvas,self.dialog["body"],(left+32,top+84),width-70,16,MUTED,27)
        if "action" not in self.dialog:
            self.button("dialog_cancel","Close",(left+width-212,top+height-97,180,57),self.cancel_dialog,"primary")
            return
        self.button("dialog_cancel","Cancel",(left+32,top+height-97,180,57),self.cancel_dialog)
        self.button("dialog_ok",self.dialog["label"],(left+228,top+height-97,width-260,57),self.accept_dialog,"primary")

    def message_size(self,available_width):
        width=min(596,available_width-16)
        return width,max(312,199+27*len(wrapped_lines(self.dialog["body"],width-70,16)))

    def render(self):
        self.weather_cue=None
        if self.system_zoom:
            if not self.system_zoom.active(self):
                self.cancel_system_zoom()
            elif self.system_zoom.ready and self.time-self.system_zoom.start < .8*system_zoom.DURATION:
                # The camera covers the play area. Reuse the destination HUD
                # until the live scene is about to become visible again.
                return
        if self.game and self.game.selected_planet is not None and self.game.selected_planet < 0:
            ship = self.selected_habitat()
            if ship:
                self.game.selected_system = ship.system_id
            else:
                self.game.selected_planet = None
                self.colony_visit = None
                if self.screen in ("planet", "colony", "shipyard", "production"):
                    self.go("galaxy")
        if self.game and self.screen in ("planet","colony","shipyard","production"):
            if not self.selected_habitat() and not self.game.system_explored(self.game.selected_system):
                self.go("system")
            elif self.screen in ("colony","shipyard","production") and not self.selected_habitat() and not self.game.system_visible(self.game.selected_system):
                self.go("planet")
            elif self.screen=="production" and self.game.planet_at(self.game.selected_system,self.game.selected_planet).owner!=PLAYER:
                self.go("planet")
        with frame_queries(self.game):
            self.draw_frame()
        self._rendered_page=system_zoom.page_id(self)

    def draw_dialog_layer(self, window_size, available, scale):
        # The page keeps its own layout and scroll position behind the modal.
        page, page_origin = self.canvas, self.viewport.topleft
        mouse = self.window_pos(self.mouse) if self.mouse != (-1,-1) else None
        if "cinematic" in self.dialog:
            # One fitted card in window pixels, independent of page scrolling.
            scale, logical, available, layout = 1., window_size, window_size, None
        elif 'body' in self.dialog and 'title' in self.dialog:
            _, height = self.message_size(available[0])
            logical = (available[0], max(available[1], height+32))
            layout = None
        elif 'strain_info' in self.dialog or 'building_info' in self.dialog or 'ship_info' in self.dialog:
            logical = (max(400, available[0]), max(360, available[1]))
            layout = None
        else:
            logical = SIZE
            layout = reference_layout(SIZE,available,'dialog',compact=False)
        overlay = self.dialog_canvas
        pixels = Canvas.fitted_pixels(layout.size if layout else logical,available,scale,window_size)
        if overlay is None or overlay.get_size()!=logical or overlay.layout!=layout or overlay.scale!=scale or overlay.pixel_size!=pixels:
            overlay = self.dialog_canvas = Canvas(logical,scale,layout,pixel_size=pixels)
        self.canvas, self.display_view = overlay, self.dialog_view
        self.dialog_view.configure(window_size,overlay,self.screen)
        if self.displayed_dialog is not self.dialog:
            self.dialog_view.offset = [self.dialog_view.maximum[0]//2, 0]
            self.dialog_view.focus = None
            self.dialog_view.configure(window_size,overlay,self.screen)
        self.displayed_dialog = self.dialog
        self.viewport = self.dialog_view.viewport.copy()
        if mouse is not None:
            self.mouse = self.logical_pos(mouse)
        overlay.text_regions = []
        overlay.fill((3,8,14))
        source = pg.Rect(-page_origin[0],-page_origin[1],*window_size)
        pg.Surface.blit(overlay,page,(-self.viewport.x,-self.viewport.y),source)
        self.draw_dialog()

    def draw_frame(self):
        width,height=self.window.get_size()
        old_canvas,old_viewport=self.canvas,self.viewport.copy()
        pointer=self.window_pos(self.mouse) if self.mouse!=(-1,-1) else None
        self.canvas,self.display_view=self.page_canvas,self.page_view
        self._rendered_window_size=(width,height)
        page=self.pause_return if self.screen=="pause" else self.screen
        scale=interface_scale((width,height),self.settings.get('ui_scale',100))
        if page=="diplomacy" and envoy.live(self):
            scale=min(scale,width/850,height/680)
        elif page=="contact":
            scale=min(scale,width/800,height/530)
        elif page=="ground":
            # Keep the complete landing dock accessible even in a tall, zoomed window.
            scale=min(scale,width/800,height/510)
        available=(round(width/scale),round(height/scale))
        logical=SIZE
        layout=None
        self.solar_layout=None
        self.campaign_page=campaign_ui.fit(self,page,available)
        if self.campaign_page:
            logical,layout=self.campaign_page.logical,self.campaign_page.layout
            if page=='empire':
                from .empire_view import layout_for
                self.empire_layout=layout_for(self,available)
        elif self.on_galaxy_chart(page):
            system_view=page=="system"
            layout_now=GalaxyLayout.fit(available,collapsed=self.inspector_collapsed,
                                        system_view=system_view,observer=bool(self.game and self.game.is_observer))
            if self.map_rect!=layout_now.chart:
                self.map_camera.resize(self.map_rect,layout_now.chart)
            self.galaxy_layout=layout_now
            logical=layout_now.size
        elif page in ('combat','ground','contact'):
            # Pausing redraws the same camera behind the native-size pause panel.
            layout=reference_layout(SIZE,available,page)
        elif page=='menu':
            # Fit the whole title and footer, even at the largest UI scale.
            logical=available
        elif page=='system' and self.game.system_explored(self.game.selected_system):
            from .system_layout import SystemLayout
            system=self.game.known_system(self.game.selected_system)
            self.solar_layout=SystemLayout.fit(available,self.game,system)
            logical=self.solar_layout.hud.size
        elif self.screen=='empire':
            from .empire_view import layout_for
            self.empire_layout=layout_for(self,available)
            logical=(self.empire_layout.width,self.empire_layout.height)
        else:
            layout=reference_layout(SIZE,available,view_profile(self))
        pixels=Canvas.fitted_pixels(layout.size if layout else logical,available,scale,(width,height))
        if self.canvas.get_size()!=logical or self.canvas.scale!=scale or self.canvas.layout!=layout or self.canvas.pixel_size!=pixels:
            self.canvas=self.page_canvas=Canvas(logical,scale,layout,pixel_size=pixels)
        self.display_view.configure((width,height),self.canvas,self.screen)
        self.viewport=self.display_view.viewport.copy()
        if pointer is not None and (self.canvas is not old_canvas or self.viewport!=old_viewport):
            self.mouse=self.logical_pos(pointer)
        self.canvas.set_clip(None)
        self.canvas.fill((3,8,14))
        self.buttons=[]
        self.technology_regions=[]
        self.module_regions=[]
        self.production_cards.clear()
        self.production_info_regions=[]
        self.canvas.text_regions=[]
        if self.campaign_page:
            if page!="diplomacy" or not envoy.live(self):
                campaign_ui.background(self)
        elif page not in ("combat","ground","contact") and self.screen not in ("splash", "menu") and not self.solar_layout:
            full=self.screen not in (*GAME_SCREENS,"pause")
            self.backdrop.draw(self.canvas,self.time,self.settings["animated_background"],full)
            if self.screen not in ("menu",*GAME_SCREENS,"pause"):
                self.backdrop.dim(self.canvas)
        rendered_screen=self.screen
        getattr(self,"draw_"+rendered_screen)()
        if self.screen!=rendered_screen:
            # A view can redirect, e.g. inspecting a still-hidden black hole.
            # Rebuild its layout and targets before another event can use them.
            return self.draw_frame()
        from .campaign_navigation import draw as draw_campaign_navigation
        if self.campaign_page:
            if self.screen!='pause':
                campaign_ui.bars(self)
        elif not self.solar_layout:  # System resource reports are drawn above the map link.
            draw_campaign_navigation(self)
        if self.dialog:
            self.draw_dialog_layer((width,height),available,scale)
        else:
            self.displayed_dialog=None
        if self.notice_error and self.notice and self.time<self.notice_until:
            message=shorten(self.notice,min(1160,self.canvas.get_width()-80),16)
            width=min(self.canvas.get_width()-24,font(16).size(message)[0]+54)
            r=pg.Rect((self.canvas.get_width()-width)//2,16,width,47)
            panel(self.canvas,r,(24,33,39),RED if self.notice_error else CYAN)
            text(self.canvas,message,(r.x+27,r.y+13),16,RED if self.notice_error else INK)
        elif self.time<self.saved_until:
            from .notifications import draw_saved
            draw_saved(self)
        from .ui import draw_text_tooltip
        draw_text_tooltip(self)

    def present(self):
        if getattr(self,'_rendered_window_size',None)!=self.window.get_size():
            self.render()
        self.display_view.present(self, self.system_zoom.draw if self.system_zoom else None)
        if not self.capture:
            audible = self.screen=="planet" and not self.dialog and self.settings["sound"]
            rain, thunder = self.weather_cue if audible and self.weather_cue else (0., None)
            self.audio.update_weather(rain, thunder)
        # A redirect can change screen before the previous canvas is replaced.
        # Start a zoom only from a page that was actually rendered and shown.
        self.presented_page=None if self.system_zoom else self._rendered_page

    def process_events(self,events):
        """Batch routine input; rebuild targets before a later click/key action."""
        generation=self.turn_generation
        regions_dirty=False
        for event in events:
            if self.turn_generation!=generation and event.type in TURN_INPUT_EVENTS:
                continue
            if regions_dirty and event.type in (pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP,pg.KEYDOWN):
                self.render()
                regions_dirty=False
            targets_unchanged=self.handle_event(event)
            if self.turn_generation!=generation:
                # A request ends this batch's commands, including when it opens
                # a production prompt instead of running the simulation.
                regions_dirty=False
            elif not targets_unchanged:
                # Hover previews may also change controls. Coalesce their
                # events, but refresh before the next actual click or key.
                regions_dirty=True

    def run(self):
        if self.screen=="splash" and not self.capture:
            from . import opening
            opening.play(self)
            if not self.running:
                return
            if not self.audio.started:
                self.audio.apply_music(self.settings["music"],self.settings["music_volume"])
            self.splash_started=self.time  # Start the fallback credit only if playback failed.
            self.clock.tick()  # Discard elapsed movie time before handling menu input.
            self.render()
        self.present()
        while self.running:
            elapsed=min(self.clock.tick(60)/1000,.1)
            self.time+=elapsed
            self.process_events(pg.event.get())
            self.update_splash()
            self.update_combat()
            update_map_input(self,elapsed,self.map_rect)
            self.render()
            self.present()
