"""Viewshed data tied to a listing's coordinates, shared by the daily imports."""

VIEW_FIELDS = ("view_deg", "view_near_km", "elev_m", "prom_m", "pano_deg", "relief_m", "view_v")
VIEW_CARRY = VIEW_FIELDS + ("view_score", "view_retry")
