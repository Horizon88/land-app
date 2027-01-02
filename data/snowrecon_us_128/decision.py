"""Decisions rely on native stops. No report promotion follows from proximity."""


def disposition(review):
    if (
        review["operating_match"]
        or review["osm"]["areas"]["nearest_m"] <= 5
        or any(x <= 5 for x in review["permit_m"])
    ):
        return "not a lead: resort or club land"
    return "unresolved"


def eligible(stop, floor):
    return bool(
        stop
        and stop["start_m"] >= floor
        and stop["road_m"] <= 1000
        and stop["drop_m"] >= 150
    )
