"""Unit and API integration tests for Smart Traffic Management & Emergency Routing."""

from fastapi.testclient import TestClient

from app.config import MAX_GREEN_TIME, MIN_GREEN_TIME
from app.core.routing import RoadNetworkRouter
from app.core.signal_controller import (
    IntersectionController,
    calculate_adaptive_green_times,
    compute_pcu,
)
from app.core.simulator import TrafficSimulationEngine, run_benchmark_comparison
from app.main import app


def test_pcu_calculation():
    counts = {"car": 4, "motorcycle": 2, "bus": 1, "truck": 1}
    # 4*1.0 + 2*0.5 + 1*2.5 + 1*3.0 = 10.5
    assert compute_pcu(counts) == 10.5


def test_adaptive_green_times_bounds():
    pcus = {"N": 100.0, "S": 0.0, "E": 5.0, "W": 15.0}
    durations = calculate_adaptive_green_times(pcus)
    for val in durations.values():
        assert MIN_GREEN_TIME <= val <= MAX_GREEN_TIME
    assert durations["N"] >= durations["W"] >= durations["E"] >= durations["S"]


def test_emergency_preemption_and_release():
    ctrl = IntersectionController("I1", "Test Chowk", 28.88, 76.62)
    ctrl.set_emergency_preemption("AMB-01", "E")
    assert ctrl.active_lane == "E"
    assert ctrl.lanes["E"].signal == "GREEN"
    assert ctrl.lanes["N"].signal == "RED"

    ctrl.clear_emergency_preemption()
    assert ctrl.preempted_by is None


def test_routing_dijkstra_and_astar():
    router = RoadNetworkRouter()
    r_astar = router.find_shortest_path("I1", "I9", algorithm="astar")
    r_dijk = router.find_shortest_path("I1", "I9", algorithm="dijkstra")
    assert r_astar["path"][0] == "I1" and r_astar["path"][-1] == "I9"
    assert r_dijk["path"][0] == "I1" and r_dijk["path"][-1] == "I9"
    assert r_astar["distance_m"] > 0
    assert r_astar["estimated_time_s"] == r_dijk["estimated_time_s"]


def test_simulation_and_benchmark():
    sim = TrafficSimulationEngine()
    ev = sim.dispatch_emergency("I1", "I9", algorithm="astar")
    assert ev.status == "EN_ROUTE"
    for _ in range(5):
        sim.step(1.0)
    state = sim.get_state()
    assert len(state["intersections"]) == 12
    assert len(state["emergencies"]) == 1

    bench = run_benchmark_comparison(steps=60)
    for level in ("low", "medium", "peak"):
        assert bench[level]["adaptive"]["avg_wait_s"] <= bench[level]["fixed"]["avg_wait_s"]


def test_api_endpoints():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "online"

        res_state = client.get("/api/state")
        assert res_state.status_code == 200
        assert len(res_state.json()["intersections"]) == 12

        res_emg = client.post(
            "/api/emergency/dispatch",
            json={"origin_id": "I1", "destination_id": "I9", "algorithm": "astar"},
        )
        assert res_emg.status_code == 200
        assert res_emg.json()["route"][0] == "I1"

        res_bench = client.get("/api/benchmark")
        assert res_bench.status_code == 200
        assert "peak" in res_bench.json()
