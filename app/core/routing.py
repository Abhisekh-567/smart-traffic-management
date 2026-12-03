"""Emergency Vehicle Routing & Green Corridor Engine using NetworkX (Dijkstra & A*)."""

import math
from typing import Dict, List, Tuple

import networkx as nx


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two GPS coordinates."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def determine_approach_lane(
    from_lat: float, from_lon: float, to_lat: float, to_lon: float
) -> str:
    """Determine which intersection approach lane (N/S/E/W) a vehicle enters from."""
    dlat = to_lat - from_lat
    dlon = to_lon - from_lon
    if abs(dlat) >= abs(dlon):
        # Moving north -> enters from South; moving south -> enters from North
        return "S" if dlat > 0 else "N"
    # Moving east -> enters from West; moving west -> enters from East
    return "W" if dlon > 0 else "E"


# 12-intersection urban road network (Rohtak / MDU & Civil Hospital corridor)
INTERSECTION_NODES: List[dict] = [
    {"id": "I1", "name": "MDU Gate No. 1", "lat": 28.8768, "lon": 76.6215},
    {"id": "I2", "name": "UIET Academic Chowk", "lat": 28.8792, "lon": 76.6258},
    {"id": "I3", "name": "Delhi Bypass Crossing", "lat": 28.8825, "lon": 76.6305},
    {"id": "I4", "name": "Sheela Bypass Chowk", "lat": 28.8860, "lon": 76.6240},
    {"id": "I5", "name": "PGIMS Medical Mor", "lat": 28.8842, "lon": 76.6152},
    {"id": "I6", "name": "Power House Chowk", "lat": 28.8895, "lon": 76.6120},
    {"id": "I7", "name": "Subhash Chowk", "lat": 28.8932, "lon": 76.6055},
    {"id": "I8", "name": "Ambedkar Chowk", "lat": 28.8955, "lon": 76.6002},
    {"id": "I9", "name": "Civil Hospital Junction", "lat": 28.8980, "lon": 76.5945},
    {"id": "I10", "name": "Model Town Crossing", "lat": 28.8888, "lon": 76.6025},
    {"id": "I11", "name": "D-Park Square", "lat": 28.8915, "lon": 76.6088},
    {"id": "I12", "name": "Sector 14 Main Chowk", "lat": 28.8865, "lon": 76.6318},
]

ROAD_EDGES: List[Tuple[str, str]] = [
    ("I1", "I2"),
    ("I2", "I3"),
    ("I3", "I12"),
    ("I12", "I4"),
    ("I2", "I4"),
    ("I1", "I5"),
    ("I4", "I5"),
    ("I4", "I6"),
    ("I5", "I6"),
    ("I5", "I10"),
    ("I10", "I11"),
    ("I11", "I6"),
    ("I6", "I7"),
    ("I11", "I7"),
    ("I7", "I8"),
    ("I10", "I8"),
    ("I8", "I9"),
    ("I7", "I9"),
]


class RoadNetworkRouter:
    """Graph-based road network supporting Dijkstra and A* shortest-time routing."""

    def __init__(self) -> None:
        self.graph = nx.DiGraph()
        self.nodes_by_id: Dict[str, dict] = {}
        self._build_graph()

    def _build_graph(self) -> None:
        for node in INTERSECTION_NODES:
            nid = node["id"]
            self.nodes_by_id[nid] = node
            self.graph.add_node(nid, **node)

        for u, v in ROAD_EDGES:
            nu, nv = self.nodes_by_id[u], self.nodes_by_id[v]
            dist = haversine_meters(nu["lat"], nu["lon"], nv["lat"], nv["lon"])
            base_speed_mps = 12.5  # ~45 km/h urban speed
            base_time = dist / base_speed_mps
            for a, b in ((u, v), (v, u)):
                self.graph.add_edge(
                    a,
                    b,
                    distance_m=round(dist, 1),
                    base_time_s=round(base_time, 2),
                    congestion_factor=0.1,
                    weight=round(base_time * 1.1, 2),
                )

    def update_edge_congestion(self, intersection_loads: Dict[str, float]) -> None:
        """Adjust road segment weights dynamically based on downstream intersection PCU."""
        for u, v, data in self.graph.edges(data=True):
            pcu = intersection_loads.get(v, 0.0)
            factor = min(2.5, pcu / 25.0)
            data["congestion_factor"] = round(factor, 3)
            data["weight"] = round(data["base_time_s"] * (1.0 + factor), 2)

    def _heuristic(self, u: str, v: str) -> float:
        nu, nv = self.nodes_by_id[u], self.nodes_by_id[v]
        dist = haversine_meters(nu["lat"], nu["lon"], nv["lat"], nv["lon"])
        return dist / 15.0  # optimistic travel time lower bound (54 km/h)

    def find_shortest_path(
        self, start_id: str, end_id: str, algorithm: str = "astar"
    ) -> dict:
        """Compute optimal route using Dijkstra or A* algorithm."""
        if start_id not in self.nodes_by_id or end_id not in self.nodes_by_id:
            raise ValueError(f"Invalid intersection IDs: {start_id} -> {end_id}")

        if algorithm.lower() == "dijkstra":
            path = nx.shortest_path(
                self.graph, source=start_id, target=end_id, weight="weight"
            )
        else:
            path = nx.astar_path(
                self.graph,
                source=start_id,
                target=end_id,
                heuristic=self._heuristic,
                weight="weight",
            )

        total_dist = 0.0
        total_time = 0.0
        for i in range(len(path) - 1):
            edge = self.graph[path[i]][path[i + 1]]
            total_dist += edge["distance_m"]
            total_time += edge["weight"]

        coords = [
            [self.nodes_by_id[nid]["lat"], self.nodes_by_id[nid]["lon"]]
            for nid in path
        ]
        return {
            "algorithm": algorithm.lower(),
            "path": path,
            "coordinates": coords,
            "distance_m": round(total_dist, 1),
            "estimated_time_s": round(total_time, 1),
        }

    def get_edges_payload(self) -> List[dict]:
        """Return unique undirected road segments with congestion level for map rendering."""
        seen = set()
        edges = []
        for u, v, data in self.graph.edges(data=True):
            key = tuple(sorted((u, v)))
            if key in seen:
                continue
            seen.add(key)
            nu, nv = self.nodes_by_id[u], self.nodes_by_id[v]
            rev = self.graph[v][u]
            avg_cong = (data["congestion_factor"] + rev["congestion_factor"]) / 2.0
            edges.append(
                {
                    "from": u,
                    "to": v,
                    "coords": [[nu["lat"], nu["lon"]], [nv["lat"], nv["lon"]]],
                    "distance_m": data["distance_m"],
                    "congestion": round(avg_cong, 2),
                }
            )
        return edges
