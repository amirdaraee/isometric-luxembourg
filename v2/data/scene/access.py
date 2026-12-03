"""Who may drive a road: v1's access flags (pipeline/project_lines.py on the main branch, kept), read from the OSM
tags of the way an edge of the graph comes from. The traffic simulation (v2/web/src/sim/traffic.ts, RoadLine.a) and
the matching of the buses' timetable (transit.py) both go by them."""
from __future__ import annotations

A_CAR = 1         # private cars and vans
A_BUS = 2         # buses
A_DEST = 4        # cars only to reach or leave a place on it, never through traffic
A_EMERGENCY = 8   # emergency vehicles on a call
A_BUS_BACK = 16   # buses may also drive against the one-way direction (a contraflow bus lane)

DRIVABLE = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
            "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link", "service", "busway"}
NO = {"no", "private", "agricultural", "forestry", "delivery", "permit", "emergency", "military", "discouraged"}
YES = {"yes", "designated", "permissive", "official"}


def access_flags(tg):
    """The flags from a way's highway and access tags. The most specific tag wins (motorcar over motor_vehicle over
    vehicle over access; bus over psv over the general ones). Conditional tags (delivery hours) are ignored."""
    k = tg.get("highway", "")
    if tg.get("area") == "yes" or k not in DRIVABLE | {"pedestrian"}:
        return A_EMERGENCY if tg.get("emergency") in YES else 0
    general = next((tg[t] for t in ("vehicle", "access") if t in tg), None)
    motor = next((tg[t] for t in ("motor_vehicle", "vehicle", "access") if t in tg), None)
    car_v = next((tg[t] for t in ("motorcar", "motor_vehicle", "vehicle", "access") if t in tg), None)
    bus_v = next((tg[t] for t in ("bus", "psv") if t in tg), None)
    bus_only = k == "busway" or tg.get("service") == "bus" or (k == "service" and bus_v == "designated")
    # Cars: never on pedestrian streets, nor on bus-only roads; otherwise as tagged. A living street (a zone de
    # rencontre: walkers first, 20 km/h) is no way through: a car is on it to reach a place on it, as on a street
    # tagged for its residents (the owner, 2 Dec 2026: "some parts of the city, normal cars cannot go"; the Montée
    # du Grund and the Rue Sigefroi carry no such tag and had through traffic).
    flags = 0
    if k != "pedestrian" and not bus_only:
        if car_v in ("destination", "customers") or (k == "living_street" and car_v is None):
            flags |= A_CAR | A_DEST
        elif car_v is None or car_v in YES:
            flags |= A_CAR
    # Buses: where tagged for them, else wherever motor traffic may pass through (not to a destination only).
    if bus_v is not None:
        if bus_v in YES:
            flags |= A_BUS
    elif bus_only or (k != "pedestrian" and (motor is None or motor in YES) and (general is None or general in YES)):
        flags |= A_BUS
    # Emergency vehicles: any street a vehicle could physically use, unless explicitly not.
    if tg.get("emergency") != "no":
        flags |= A_EMERGENCY
    if flags & A_BUS and tg.get("oneway") == "yes" and "no" in (tg.get("oneway:bus"), tg.get("oneway:psv")):
        flags |= A_BUS_BACK
    return flags


def way_tags(osm_elements):
    """OSM way id -> tags, from a fetched Overpass result's elements."""
    return {el["id"]: el.get("tags", {}) for el in osm_elements if el["type"] == "way"}
