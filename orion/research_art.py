"""Research illustrations. IDs are stable across campaigns and balance profiles."""
from functools import lru_cache
from math import sin, cos, tau

import numpy as np
import pygame as pg

from .ui import ASSETS

SHEETS = (
    (
        "compact_reactors radiation_shields ion_drives",
        "lightweight_alloys medical_centres cultural_exchange",
    ),
    (
        "targeting_computers pulse_beams fusion_torpedoes electronic_countermeasures",
        "ion_beams precision_beam_optics advanced_flak quantum_optics",
        "mirv_torpedoes predictive_fire_control plasma_beams siege_weapons",
        "interceptor_drones graviton_beams torpedo_guidance bomber_drones",
    ),
    (
        "particle_beams phased_beams quantum_targeting heavy_beam_mounts",
        "disruptor_beams antimatter_torpedoes module_laser module_torpedo",
        "module_armor regenerative_shields hardened_shields barrier_fields",
        "subspace_interdiction advanced_fortifications ascension_theory orbital_defense_systems",
    ),
    (
        "fusion_drives composite_structures reinforced_armor cryogenic_fuel_tanks",
        "long_range_sensors automated_damage_control colonial_navigation deep_space_logistics",
        "antimatter_fuel_tanks subspace_scanners spatial_compression_tanks advanced_jump_drives",
        "prefabricated_structures orbital_assembly modular_spaceframes molecular_shipbuilding",
    ),
    (
        "mass_ship_production stellar_forge_engineering asteroid_engineering civil_engineering",
        "trade_algorithms commerce_guilds industrial_force_fields superconductors",
        "symbiotic_farming habitat_shields thermal_barriers barren_habitats",
        "colony_biogenesis ecology_networks adaptive_ecology terraforming_facilities",
    ),
    (
        "biosphere_restoration population_engineering research_instruments field_laboratories",
        "scientific_institutes research_networks distributed_computing gravitic_mapping",
        "planetary_data_vaults event_horizon_navigation relic_analysis planetary_observatories",
        "quantum_research_archives planetary_automation deep_core_drills automated_refineries",
    ),
)
# The painted sheets have slightly uneven gutters. Split in clear pixels.
EDGES = (
    ((0,510,1012,1536), (0,497,1024)),
    ((0,318,621,937,1254), (0,312,625,933,1254)),
    ((0,310,625,937,1254), (0,312,621,931,1254)),
    ((0,316,627,932,1254), (0,320,621,935,1254)),
    ((0,310,630,940,1254), (0,310,622,933,1254)),
    ((0,319,627,937,1254), (0,314,612,929,1254)),
)
INDEX = {key: (sheet, col, row)
         for sheet, rows in enumerate(SHEETS)
         for row, names in enumerate(rows)
         for col, key in enumerate(names.split())}


def equipment(module):
    from .improvements import targets
    spec = targets().get(module)
    return (spec.technology if spec else None) or "module_"+module


@lru_cache(maxsize=2)
def _load(sheet):
    try:
        return pg.image.load(str(ASSETS / "research" / f"projects-{sheet}.png"))
    except (OSError, pg.error):
        return None


@lru_cache(maxsize=96)
def image(key):
    if key not in INDEX:
        return None
    sheet, col, row = INDEX[key]
    source = _load(sheet)
    xs,ys = EDGES[sheet]
    if source is None or source.get_size() != (xs[-1],ys[-1]):
        return None
    cell = source.subsurface((xs[col],ys[row],xs[col+1]-xs[col],ys[row+1]-ys[row]))
    bounds = cell.get_bounding_rect(min_alpha=60)
    if bounds.w and bounds.h:
        return cell.subsurface(bounds.inflate(6,6).clip(cell.get_rect())).copy()


@lru_cache(maxsize=48)
def _scaled(key, size):
    return pg.transform.smoothscale(image(key), size)


@lru_cache(maxsize=8)
def _emission(key, size):
    # Isolate luminous, saturated detail. Transparent margins never glow.
    sprite = _scaled(key, size)
    rgb = pg.surfarray.array3d(sprite).astype('f')
    alpha = pg.surfarray.array_alpha(sprite)
    hi = rgb.max(axis=2)
    gain = np.clip((hi-140)/100,0,1)*np.clip((hi-rgb.min(axis=2)-38)/100,0,1)
    gain *= alpha/255
    glow = pg.Surface(size)
    pg.surfarray.blit_array(glow,(rgb*gain[:,:,None]*.42).astype('uint8'))
    return glow


def _motion(surface, key, box, clock):
    wave = .5+.5*sin(clock*2.35)
    if key in ('ion_drives','fusion_drives','advanced_jump_drives'):
        wave = .56+.26*sin(clock*8)+.15*sin(clock*17)
    light = _emission(key,box.size).copy()
    light.fill((round(190*wave),)*3,special_flags=pg.BLEND_RGB_MULT)
    w,h = box.size
    if key in ('radiation_shields','hardened_shields','regenerative_shields','barrier_fields'):
        y = round(h*(clock*.32%1))
        band = pg.Rect(0,y-h//15,w,max(1,h//8))
        light.blit(_emission(key,box.size),(0,max(0,band.y)),band.clip(light.get_rect()),
                   special_flags=pg.BLEND_RGB_ADD)
    elif key in ('medical_centres','population_engineering'):
        centers = (.265,) if key=='medical_centres' else (.292,.712)
        for cx in centers:
            for i in range(19):
                a = clock*2.4+i*.52
                for sign in (-1,1):
                    pt = round(w*(cx+sign*.063*cos(a))),round(h*(.23+.016*i))
                    pg.draw.circle(light,(36,107,72),pt,max(1,round(w*.006*(1+.4*sign*sin(a)))))
    elif key in ('cultural_exchange','gravitic_mapping','quantum_targeting'):
        cx,cy = (.5,.454) if key=='cultural_exchange' else (.50,.43)
        for i in range(3):
            a = clock*1.35+i*tau/3
            pt = round(w*(cx+.175*cos(a))),round(h*(cy+.06*sin(a)-.025*cos(a)))
            pg.draw.circle(light,(94,188,253),pt,max(1,round(w*.009)))
    pg.Surface.blit(surface,light,box,special_flags=pg.BLEND_RGB_ADD)


def draw(app, key, rect, *, animate=False):
    """Return false to preserve existing building, ship and custom-mod fallbacks."""
    source = image(key)
    if source is None:
        return False
    s = app.canvas
    area = s.rect(rect) if hasattr(s,'logical_rect') else pg.Rect(rect)
    if area.w<2 or area.h<2:
        return True
    box = source.get_rect().fit(area)
    pg.Surface.blit(s,_scaled(key,box.size),box)
    if animate and app.settings.get('animated_background',True):
        _motion(s,key,box,app.time)
    return True
