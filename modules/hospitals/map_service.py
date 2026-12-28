"""Provider abstraction. If the project already has a map/location service, make it implement MapProvider
and delete NullProvider. Keys live in server env only - never sent to the frontend."""
import math
from abc import ABC, abstractmethod

def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(lon2-lon1)/2)**2
    return 2*r*math.asin(math.sqrt(a))

class MapProvider(ABC):
    @abstractmethod
    def geocode(self, address: str) -> tuple[float, float] | None: ...
    @abstractmethod
    def reverse_geocode(self, lat: float, lon: float) -> dict | None: ...
    @abstractmethod
    def search_places(self, query: str, near: tuple[float, float] | None = None) -> list[dict]: ...

class NullProvider(MapProvider):
    def geocode(self, address): return None
    def reverse_geocode(self, lat, lon): return None
    def search_places(self, query, near=None): return []

class MapService:
    def __init__(self, provider: MapProvider | None = None): self.provider = provider or NullProvider()
    def geocode(self, a): return self.provider.geocode(a)
    def reverse_geocode(self, lat, lon): return self.provider.reverse_geocode(lat, lon)
    def search_places(self, q, near=None): return self.provider.search_places(q, near)
    @staticmethod
    def distance(a, b) -> float: return haversine_km(a[0], a[1], b[0], b[1])
    @staticmethod
    def bounding_box(lat, lon, radius_km):
        dlat = radius_km / 111.0
        dlon = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
        return lat-dlat, lat+dlat, lon-dlon, lon+dlon

def directions_url(lat, lon) -> str:  # vendor-neutral link; no key needed
    return f"https://www.openstreetmap.org/directions?to={lat}%2C{lon}"
