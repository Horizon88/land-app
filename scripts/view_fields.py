"""Viewshed data tied to a listing's coordinates, shared by the daily imports."""

VIEW_FIELDS = ("view_deg", "view_near_km", "elev_m", "prom_m", "pano_deg", "relief_m", "view_v")
VIEW_CARRY = VIEW_FIELDS + ("view_score", "view_retry")

# A pin geocoded from the town name only (scripts/town_geocode.py): good enough for the map and
# country/region filters, never for a view measurement or a "300 m to the lift" claim.
TOWN_PIN = "town"


def town_pin(row):
    return row.get("loc_src") == TOWN_PIN


def carry_verified_view(row, previous):
    """Manual evidence follows a matching listing, even if its map pin moves."""
    if previous.get("view_verified") is True and previous.get("tp") == row.get("tp"):
        row["view_verified"] = True
        if previous.get("v"):
            row["v"] = previous["v"]
