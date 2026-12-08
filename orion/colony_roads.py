"""Rebuild surface streets from the colony's saved sites in completion order."""

from functools import lru_cache
from heapq import heappop, heappush
from math import ceil, dist, floor, hypot, inf, pi, sin

from . import colony_layout
from .advanced_buildings import ART_FAMILIES
from .buildings import facility_family


# The surface artwork has an open valley below its horizon. These ellipses
# mark scree, tree stands, crevasses, and shorelines in the site's coordinate
# system. High costs still allow access to a player-placed coastal facility.
# Each entry is (centre x, centre y, x radius, y radius, travel penalty).
ROUGH_GROUND = {
    "Terran": ((75, 358, 125, 64, 9), (449, 278, 81, 19, 3),
               (884, 251, 103, 34, 5), (1257, 298, 77, 21, 3), (807, 375, 84, 20, 3)),
    "Gaia": ((88, 350, 124, 54, 7), (453, 302, 94, 24, 4), (919, 216, 92, 23, 3),
             (1130, 360, 92, 23, 4)),
    "Desert": ((87, 352, 155, 66, 10), (452, 282, 110, 30, 5),
               (1016, 259, 108, 24, 5), (1208, 327, 83, 25, 4)),
    "Ice": ((68, 339, 146, 68, 12), (408, 299, 112, 22, 6), (779, 315, 92, 20, 6),
            (1324, 360, 136, 46, 9)),
    "Barren": ((120, 335, 166, 52, 7), (421, 278, 95, 22, 4),
               (916, 254, 105, 25, 5), (1210, 349, 97, 30, 5)),
    "Ocean": ((36, 185, 308, 81, 35), (1330, 159, 258, 69, 35),
              (1140, 383, 94, 26, 22), (429, 301, 77, 20, 3)),
    "Volcanic": ((59, 348, 168, 71, 10), (497, 270, 99, 22, 4),
                 (948, 251, 117, 28, 7), (1216, 164, 120, 32, 18)),
    "Toxic": ((97, 353, 143, 59, 8), (470, 281, 107, 24, 5),
              (923, 248, 108, 26, 5), (1212, 331, 84, 28, 4)),
}

# Entrance position in the opaque sprite, then the offset from its mid-bottom
# to the public end of the driveway, as fractions of site width and height.
DOORS = {
    "headquarters": (.34, .89, -.17, .15),
    "shipyard": (.19, .78, -.54, -.08),
    "factory": (.39, .87, -.16, .08),
    "research_lab": (.50, .79, .04, .10),
    "hydroponic_farm": (.28, .81, .10, .09),
    "mine": (.56, .87, -.05, .09),
}


def door(identifier):
    family = ART_FAMILIES.get(identifier, facility_family(identifier))
    return DOORS.get(family, (.44, .91, -.13, .11))


def gate(building):
    identifier, (x, bottom, width, height) = building
    _, _, offset, setback = door(identifier)
    return (max(0, min(colony_layout.WIDTH-1, round(x+offset*width))),
            max(TOP, min(colony_layout.HEIGHT-1, round(bottom+setback*height))))


STEP = 12
TOP = 144
COLS = (colony_layout.WIDTH-1)//STEP
ROWS = (colony_layout.HEIGHT-TOP)//STEP
# The painting foreshortens distances into the valley.
NEIGHBORS = [(dx, dy, hypot(dx, 1.8*dy)) for dx in range(-2, 3) for dy in range(-2, 3)
             if 0 < dx*dx+dy*dy <= 5 and (abs(dx) == 1 or abs(dy) == 1)]


def cell(point):
    x, y = point
    return max(0, min(COLS-1, round(x/STEP)-1)), max(0, min(ROWS-1, round((y-TOP)/STEP)))


def centre(node):
    col, row = node
    return (col+1)*STEP, TOP+row*STEP


@lru_cache(maxsize=12)
def terrain_costs(biome):
    result = {}
    for row in range(ROWS):
        for col in range(COLS):
            x, y = centre((col, row))
            cost = 1+.08*(1+sin(x/78+y/35))  # Gentle variation across even an open meadow.
            for cx, cy, rx, ry, penalty in ROUGH_GROUND.get(biome, ()):
                radius = ((x-cx)/rx)**2+((y-cy)/ry)**2
                cost += penalty*max(0, 1-radius)**2
            result[col, row] = cost
    return result


def street_costs(biome, buildings):
    costs = terrain_costs(biome).copy()
    for _, (x, bottom, width, height) in buildings:
        # A tower can hide a road behind it. Only its foundation occupies ground.
        left = max(0, ceil((x-width*.43-5)/STEP)-1)
        right = min(COLS-1, floor((x+width*.43+5)/STEP)-1)
        top = max(0, ceil((bottom-height*.29-3-TOP)/STEP))
        base = min(ROWS-1, floor((bottom+2-TOP)/STEP))
        rear = max(0, ceil((bottom-height*.88-TOP)/STEP))
        # Prefer an equally short lane that the player can see all the way
        # along. Going behind a roof remains possible on crowded sites.
        for row in range(rear, top):
            for col in range(left, right+1):
                costs[col, row] += 3.6
        for row in range(top, base+1):
            for col in range(left, right+1):
                costs[col, row] += 300
    return costs


def connect(start, network, costs):
    """Least-cost path from a gate to any sampled point on an existing street."""
    origin = cell(start)
    queue = [(0.0, origin)]
    distance, parent = {origin: 0.0}, {}
    while queue:
        travelled, node = heappop(queue)
        if travelled != distance[node]:
            continue
        if node in network:
            path = [network[node]]
            while node != origin:
                node = parent[node]
                if node != origin:
                    path.append(centre(node))
            return [start, *reversed(path)]
        col, row = node
        for dx, dy, length in NEIGHBORS:
            other = col+dx, row+dy
            if other not in costs:
                continue
            weight = (costs[node]+costs[other])*.5
            if abs(dx) == 2 or abs(dy) == 2:
                # The two cells under a long diagonal matter at cliff edges.
                a = col+int(dx/2), row+int(dy/2)
                b = other[0]-int(dx/2), other[1]-int(dy/2)
                weight = (weight+costs[a]+costs[b])/3
            elif dx and dy:
                weight = max(weight, min(costs[col+dx, row], costs[col, row+dy]))
            value = travelled+weight*length
            if value < distance.get(other, inf):
                distance[other], parent[other] = value, node
                heappush(queue, (value, other))


def main_street(shipyard, capital, costs):
    """Lay the first service road out from the palace steps to the hangar ramp."""
    dx, dy = shipyard[0]-capital[0], shipyard[1]-capital[1]
    if abs(dx) < 120:
        return connect(shipyard, {cell(capital): capital}, costs)
    controls = [shipyard]
    # Leave each forecourt facing outwards and make a shallow S across the
    # meadow. A cliff or a later building can displace an individual section.
    for along, depth in ((.88, 1.04), (.61, .65), (.34, .71), (.09, .48), (.012, .25)):
        p = round(capital[0]+along*dx), round(capital[1]+depth*dy)
        if costs[cell(p)] < 2:
            controls.append(p)
    controls.append(capital)
    path = [shipyard]
    for a, b in zip(controls, controls[1:]):
        samples = max(1, ceil(hypot(b[0]-a[0], b[1]-a[1])/STEP))
        clear = all(costs[cell((a[0]+(b[0]-a[0])*i/samples, a[1]+(b[1]-a[1])*i/samples))] < 2
                    for i in range(1, samples))
        path.extend([b] if clear else connect(a, {cell(b): b}, costs)[1:])
    return path


def curve(path, costs=None):
    """Round grid bends, then sample the actual centreline for future junctions."""
    # Keep enough guide points to skirt obstacles, without an angled corner
    # at every grid step. The end samples stay at the two real junctions.
    points = [path[0]]
    for p in path[1:-1]:
        if hypot(p[0]-points[-1][0], p[1]-points[-1][1]) >= 36:
            points.append(p)
    points.append(path[-1])
    if costs and len(points) > 3:
        # Slight grading along a long straight keeps gravel lanes from following
        # grid axes. Keep the two gates fixed and stay on comparable ground.
        distance = [0.0]
        for a, b in zip(points, points[1:]):
            distance.append(distance[-1]+hypot(b[0]-a[0], b[1]-a[1]))
        graded = points.copy()
        for i, (x, y) in enumerate(points[1:-1], 1):
            dx, dy = points[i+1][0]-points[i-1][0], points[i+1][1]-points[i-1][1]
            t = distance[i]/distance[-1]
            bend = 10*sin(pi*t)*sin(2.6*pi*t+points[0][0]/81)/max(1, hypot(dx, dy))
            trial = x-dy*bend, y+dx*bend
            if costs[cell(trial)] <= costs[cell((x, y))]+.3:
                graded[i] = trial
        points = graded
    for _ in range(3):
        smooth = [points[0]]
        for (x, y), (xx, yy) in zip(points, points[1:]):
            smooth.extend(((.75*x+.25*xx, .75*y+.25*yy), (.25*x+.75*xx, .25*y+.75*yy)))
        points = [*smooth, points[-1]]
    result = []
    for a, b in zip(points, points[1:]):
        steps = max(1, ceil(hypot(b[0]-a[0], b[1]-a[1])/5))
        for i in range(steps):
            p = round(a[0]+(b[0]-a[0])*i/steps), round(a[1]+(b[1]-a[1])*i/steps)
            if not result or p != result[-1]:
                result.append(p)
    if result[-1] != path[-1]:
        result.append(path[-1])
    return tuple(result)


def bypass(street, site, costs):
    """Keep the original centreline on both sides of a newly built foundation."""
    x, bottom, width, height = site
    crossing = [i for i, (px, py) in enumerate(street)
                if abs(px-x) <= width*.43+4 and bottom-height*.29-3 <= py <= bottom+3]
    if not crossing:
        return street
    first = max(0, crossing[0]-6)
    last = min(len(street)-1, crossing[-1]+6)
    end = street[last]
    detour = connect(street[first], {cell(end): end}, costs)
    return street[:first]+curve(detour, costs)+street[last+1:]


def access_lane(start, network, freight, costs):
    """Find a public junction, favouring a shared loading road for a nearby industrial site."""
    targets = network
    if freight:
        nearest_freight = min(freight.values(), key=lambda p: dist(start, p))
        nearest_public = min(dist(start, p) for p in network.values())
        if dist(start, nearest_freight) <= 1.4*nearest_public+20:
            targets = freight
            costs = costs.copy()
            # Loaded vehicles favour a direct grade between the loading yards.
            low, high = sorted((start[1], nearest_freight[1]))
            for node in costs:
                y = centre(node)[1]
                costs[node] += (max(0, low-y-18, y-high-18)/30)**2
            for node in network.keys()-freight.keys():
                costs[node] += 18
    street = curve(connect(start, targets, costs), costs)
    # Join the first street encountered, even if a detour meets a different
    # one first. This also avoids coincident lanes through a narrow pass.
    for j, p in enumerate(street[:-1]):
        nearby = network.get(cell(p))
        if nearby and dist(p, nearby) <= 5:
            return street[:j]+(nearby,) if j else (start, nearby)
    return street


@lru_cache(maxsize=128)
def plan(biome, buildings):
    """Completed sites arrive in saved build order, independent of the queue or camera."""
    if len(buildings) < 2:
        return ()
    previous = plan(biome, buildings[:-1])
    costs = street_costs(biome, buildings)
    root = gate(buildings[0])
    network = {cell(root): root}
    freight = {}
    roads = []
    connected = {root}
    for i, building in enumerate(buildings[1:]):
        start = gate(building)
        family = ART_FAMILIES.get(building[0], facility_family(building[0]))
        industrial = family in ("mine", "factory", "trade_center", "space_hub")
        if i < len(previous) and previous[i][-1] in connected:
            street = bypass(previous[i], buildings[-1][1], costs)
        elif not roads and buildings[0][0] == "headquarters" and building[0] == "shipyard":
            street = curve(main_street(start, root, costs), costs)
        else:
            street = access_lane(start, network, freight if industrial else {}, costs)
        roads.append(street)
        connected.update(street)
        if len(roads) == 1:
            network.clear()
        # A branching lane meets the public stretch of street instead of
        # cluttering a doorway. Very short lanes can still share a junction.
        setback = min(54, .30*hypot(street[-1][0]-street[0][0], street[-1][1]-street[0][1]))
        open_street = [p for p in street if hypot(p[0]-street[0][0], p[1]-street[0][1]) >= setback and
                       hypot(p[0]-root[0], p[1]-root[1]) >= 26]
        for point in open_street or [street[len(street)//2]]:
            node = cell(point)
            # Keep the sample closest to the cell centre for a clean, exact join.
            old = network.get(node)
            x, y = centre(node)
            if old is None or (point[0]-x)**2+(point[1]-y)**2 < (old[0]-x)**2+(old[1]-y)**2:
                network[node] = point
            if industrial:
                freight[node] = point
    return tuple(roads)
