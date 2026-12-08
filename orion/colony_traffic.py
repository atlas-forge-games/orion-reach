"""Occasional round trips on the actual colony streets, in surface coordinates."""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
from math import atan2, ceil, cos, dist, hypot, inf, pi, sin, tau

from . import colony_roads
from .buildings import facility_family

DEPTH = .55  # Foreshortening of the painted ground plane.


def _distance(a, b):
    return hypot(a[0]-b[0], (a[1]-b[1])/DEPTH)


def _mix(a, b, t):
    return a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1])


def _graph(streets):
    graph = defaultdict(dict)
    for street in streets:
        for a, b in zip(street, street[1:]):
            if a != b:
                graph[a][b] = graph[b][a] = _distance(a, b)
    return graph


def _directions(graph, start, end):
    distances, previous = {start: 0.}, {}
    queue = [(0., start)]
    while queue:
        distance, node = heappop(queue)
        if distance != distances[node]:
            continue
        if node == end:
            path = [end]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return path[::-1]
        for other, cost in graph[node].items():
            trial = distance+cost
            if trial < distances.get(other, inf):
                previous[other], distances[other] = node, trial
                heappush(queue, (trial, other))
    return []


class RoadRoute:
    """Precompute rounded wheel tracks, steering and corner speeds once per itinerary."""

    def __init__(self, path):
        points, lengths = [path[0]], [0.]
        for point in path[1:]:
            step = _distance(points[-1], point)
            if step > .01:
                points.append(point)
                lengths.append(lengths[-1]+step)
        length = lengths[-1]
        count = max(1, ceil(length/2))

        def position(at):
            at = max(0., min(at, length))
            i = min(len(points)-2, bisect_right(lengths, at)-1)
            return _mix(points[i], points[i+1], (at-lengths[i])/(lengths[i+1]-lengths[i]))

        raw_angles, self.track = [], []
        for i in range(count+1):
            at = i*length/count
            a, b = position(at-4), position(at+4)
            angle = atan2((b[1]-a[1])/DEPTH, b[0]-a[0])
            if raw_angles:
                angle = raw_angles[-1]+(angle-raw_angles[-1]+pi) % tau-pi
            raw_angles.append(angle)
            window = min(8, at, length-at)
            midpoint = _mix(position(at-window), position(at+window), .5)
            self.track.append(_mix(position(at), midpoint, .5))

        # A long wheelbase starts steering before its centre reaches a junction.
        self.angles = [sum((9-abs(k))*raw_angles[min(count, max(0, i+k))]
                           for k in range(-8, 9))/81 for i in range(count+1)]
        self.travel = [0.]
        for i in range(1, count+1):
            bend = abs(self.angles[min(count, i+5)]-self.angles[max(0, i-5)])
            self.travel.append(self.travel[-1]+length/count*(1+min(1.7, bend)))
        self.effort = self.travel[-1]

    def pose(self, at, reverse=False, turn=0.):
        """A narrow right-hand lane opens out into a small turning arc at each stop."""
        at = max(0., min(at, self.effort))
        i = min(len(self.track)-2, bisect_right(self.travel, at)-1)
        fraction = (at-self.travel[i])/(self.travel[i+1]-self.travel[i])
        x, y = _mix(self.track[i], self.track[i+1], fraction)
        angle = self.angles[i]+fraction*(self.angles[i+1]-self.angles[i])
        if reverse:
            angle += pi
        radius = 1.65+2.85*max(0., 1-min(at, self.effort-at)/18)
        # Sweep from one lane to the other, tangent to each leg at the endpoints.
        side, ahead = radius*cos(turn), radius*sin(turn)
        x += ahead*cos(angle)-side*sin(angle)
        y += (ahead*sin(angle)+side*cos(angle))*DEPTH
        return (x, y), angle-turn


@dataclass(frozen=True)
class Service:
    kind: str
    route: RoadRoute
    speed: float
    departure: float
    layover: float

    @property
    def ramp(self):
        return min(1.1, self.route.effort/self.speed)

    @property
    def driving_time(self):
        return self.route.effort/self.speed+self.ramp

    def driving_pose(self, elapsed, reverse):
        if elapsed < self.ramp:
            at = .5*self.speed*elapsed**2/self.ramp
        elif self.driving_time-elapsed < self.ramp:
            at = self.route.effort-.5*self.speed*(self.driving_time-elapsed)**2/self.ramp
        else:
            at = self.speed*(elapsed-self.ramp*.5)
        return self.route.pose(self.route.effort-at if reverse else at, reverse)

    def pose(self, seconds):
        if seconds < self.departure:
            return self.route.pose(0.)
        turning_time = 3.0
        leg = self.driving_time+self.layover+turning_time
        phase = (seconds-self.departure) % (2*leg)
        reverse = phase >= leg
        elapsed = phase-leg if reverse else phase
        if elapsed < self.driving_time:
            return self.driving_pose(elapsed, reverse)
        t = max(0., (elapsed-self.driving_time-self.layover)/turning_time)
        turn = pi*t*t*(3-2*t)
        return self.route.pose(0. if reverse else self.route.effort, reverse, turn)


@lru_cache(maxsize=64)
def services(biome, buildings, entrances, active, stops):
    """Road gates identify individual copies of facilities, including custom sites."""
    streets = colony_roads.plan(biome, buildings)
    if not streets or not stops:
        return ()
    graph = _graph(streets)
    facilities, doors = defaultdict(list), {}
    for building, entrance, operating in zip(buildings, entrances, active):
        gate = colony_roads.gate(building)
        if operating and gate in graph:
            facilities[facility_family(building[0])].append(gate)
            doors[gate] = entrance

    result = []
    # Prefer the western residential cluster; an early colony uses the civic neighbourhood.
    for family in ("research_lab", "headquarters", "shipyard", "hydroponic_farm"):
        pairs = [(lot in (2, 3, 4), stop, dest) for lot, stop in stops for dest in facilities[family]
                 if stop in graph and _distance(stop, dest) >= 24]
        if pairs:
            _, start, end = max(pairs, key=lambda pair: (pair[0], dist(pair[1], pair[2])))
            path = _directions(graph, start, end)
            if path:
                path.append(_mix(end, doors[end], .60))
                result.append(Service("minibus", RoadRoute(path), 43., .9, 17.))
                break

    pairs = [(mine, factory) for mine in facilities["mine"] for factory in facilities["factory"]
             if _distance(mine, factory) >= 24]
    if pairs:
        start, end = min(pairs, key=lambda pair: dist(*pair))
        path = _directions(graph, start, end)
        if path:
            path = [_mix(start, doors[start], .37), *path, _mix(end, doors[end], .45)]
            result.append(Service("freight", RoadRoute(path), 45., 2.4, 23.))
    return tuple(result)
