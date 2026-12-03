"""Adaptive Signal Controller with PCU density weighting, starvation prevention, and emergency preemption."""

from dataclasses import dataclass, field
from typing import Dict, Optional

from app.config import (
    BASE_CYCLE_TIME,
    FIXED_TIMER_GREEN,
    LANES,
    MAX_GREEN_TIME,
    MIN_GREEN_TIME,
    PCU_WEIGHTS,
    STARVATION_WAIT_LIMIT,
    YELLOW_TIME,
)


def compute_pcu(vehicle_counts: Dict[str, int]) -> float:
    """Compute Passenger Car Unit (PCU) score from vehicle counts by class."""
    total = 0.0
    for v_type, count in vehicle_counts.items():
        total += count * PCU_WEIGHTS.get(v_type, 1.0)
    return round(total, 2)


def calculate_adaptive_green_times(
    lane_pcus: Dict[str, float],
    min_green: int = MIN_GREEN_TIME,
    max_green: int = MAX_GREEN_TIME,
    cycle_time: int = BASE_CYCLE_TIME,
) -> Dict[str, int]:
    """Allocate green-light duration per lane proportional to its PCU density."""
    total_pcu = sum(max(0.0, v) for v in lane_pcus.values())
    num_lanes = len(LANES)
    allocatable = max(0, cycle_time - num_lanes * min_green)

    durations: Dict[str, int] = {}
    for lane in LANES:
        if total_pcu <= 0:
            durations[lane] = min_green
        else:
            share = max(0.0, lane_pcus.get(lane, 0.0)) / total_pcu
            raw = min_green + round(share * allocatable)
            durations[lane] = max(min_green, min(max_green, int(raw)))
    return durations


@dataclass
class LaneState:
    """State of a single approach lane at an intersection."""

    queue_vehicles: int = 0
    vehicle_counts: Dict[str, int] = field(
        default_factory=lambda: {"car": 0, "motorcycle": 0, "bus": 0, "truck": 0}
    )
    pcu: float = 0.0
    wait_time: float = 0.0
    signal: str = "RED"  # GREEN, YELLOW, RED


@dataclass
class IntersectionController:
    """Manages signal phases for a 4-way intersection."""

    intersection_id: str
    name: str
    lat: float
    lon: float
    mode: str = "adaptive"  # "adaptive" or "fixed"
    active_lane: str = "N"
    phase_state: str = "GREEN"  # "GREEN" or "YELLOW"
    remaining_time: int = 20
    allocated_green: int = 20
    preempted_by: Optional[str] = None
    preempted_lane: Optional[str] = None
    manual_override_lane: Optional[str] = None
    lanes: Dict[str, LaneState] = field(
        default_factory=lambda: {lane: LaneState() for lane in LANES}
    )

    def __post_init__(self) -> None:
        self._sync_lane_signals()

    def _sync_lane_signals(self) -> None:
        for lane, state in self.lanes.items():
            if lane == self.active_lane:
                state.signal = self.phase_state
            else:
                state.signal = "RED"

    def set_emergency_preemption(self, vehicle_id: str, approach_lane: str) -> None:
        """Force target approach lane to GREEN and hold conflicting lanes at RED."""
        if approach_lane not in LANES:
            approach_lane = "N"
        self.preempted_by = vehicle_id
        self.preempted_lane = approach_lane
        self.active_lane = approach_lane
        self.phase_state = "GREEN"
        self.remaining_time = 15
        self.allocated_green = 15
        self._sync_lane_signals()

    def clear_emergency_preemption(self) -> None:
        """Release emergency override and resume normal scheduling."""
        if self.preempted_by is not None:
            self.preempted_by = None
            self.preempted_lane = None
            self.remaining_time = min(self.remaining_time, 5)

    def set_manual_override(self, lane: Optional[str]) -> None:
        """Manually force a specific lane to GREEN, or None to resume auto."""
        if lane is None:
            self.manual_override_lane = None
            return
        if lane in LANES:
            self.manual_override_lane = lane
            self.active_lane = lane
            self.phase_state = "GREEN"
            self.remaining_time = 25
            self.allocated_green = 25
            self._sync_lane_signals()

    def _select_next_lane(self) -> str:
        """Choose next lane using starvation-prevention threshold, then highest PCU."""
        # Check for starved lanes with waiting vehicles
        starved = [
            (lane, st.wait_time)
            for lane, st in self.lanes.items()
            if lane != self.active_lane and st.queue_vehicles > 0 and st.wait_time >= STARVATION_WAIT_LIMIT
        ]
        if starved:
            starved.sort(key=lambda x: x[1], reverse=True)
            return starved[0][0]

        if self.mode == "fixed":
            idx = LANES.index(self.active_lane)
            return LANES[(idx + 1) % len(LANES)]

        # Adaptive: pick non-active lane with highest PCU (tie-break by round-robin)
        candidates = [lane for lane in LANES if lane != self.active_lane]
        candidates.sort(
            key=lambda l: (self.lanes[l].pcu, self.lanes[l].wait_time),
            reverse=True,
        )
        return candidates[0]

    def step(self, dt: float = 1.0) -> None:
        """Advance signal timer by dt seconds."""
        # Update wait times on RED lanes that have queued vehicles
        for lane, st in self.lanes.items():
            if st.signal == "RED" and st.queue_vehicles > 0:
                st.wait_time += dt
            elif st.signal == "GREEN":
                st.wait_time = 0.0

        # If under emergency preemption or manual override, hold GREEN
        if self.preempted_by is not None or self.manual_override_lane is not None:
            self.phase_state = "GREEN"
            self.remaining_time = max(1, self.remaining_time)
            self._sync_lane_signals()
            return

        self.remaining_time -= int(dt)
        # Adaptive gap-out: if active lane cleared its queue and another lane is waiting, switch early
        if (
            self.mode == "adaptive"
            and self.phase_state == "GREEN"
            and self.lanes[self.active_lane].queue_vehicles == 0
            and (self.allocated_green - self.remaining_time) >= 6
            and any(st.queue_vehicles > 0 for l, st in self.lanes.items() if l != self.active_lane)
        ):
            self.remaining_time = 0

        if self.remaining_time > 0:
            return

        if self.phase_state == "GREEN":
            self.phase_state = "YELLOW"
            self.remaining_time = YELLOW_TIME
            self._sync_lane_signals()
        else:
            # Transition from YELLOW -> next lane GREEN
            next_lane = self._select_next_lane()
            self.active_lane = next_lane
            self.phase_state = "GREEN"

            if self.mode == "fixed":
                green = FIXED_TIMER_GREEN
            else:
                lane_pcus = {l: st.pcu for l, st in self.lanes.items()}
                durations = calculate_adaptive_green_times(lane_pcus)
                green = durations[next_lane]

            self.allocated_green = green
            self.remaining_time = green
            self._sync_lane_signals()

    def to_dict(self) -> dict:
        return {
            "id": self.intersection_id,
            "name": self.name,
            "lat": self.lat,
            "lon": self.lon,
            "mode": self.mode,
            "active_lane": self.active_lane,
            "phase_state": self.phase_state,
            "remaining_time": self.remaining_time,
            "allocated_green": self.allocated_green,
            "preempted_by": self.preempted_by,
            "preempted_lane": self.preempted_lane,
            "manual_override_lane": self.manual_override_lane,
            "total_queue": sum(st.queue_vehicles for st in self.lanes.values()),
            "total_pcu": round(sum(st.pcu for st in self.lanes.values()), 2),
            "lanes": {
                lane: {
                    "queue_vehicles": st.queue_vehicles,
                    "vehicle_counts": dict(st.vehicle_counts),
                    "pcu": st.pcu,
                    "wait_time": round(st.wait_time, 1),
                    "signal": st.signal,
                }
                for lane, st in self.lanes.items()
            },
        }
