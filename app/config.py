"""Configuration constants for Smart Traffic Management & Emergency Routing."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Passenger Car Unit (PCU) weights per vehicle class
PCU_WEIGHTS = {
    "car": 1.0,
    "motorcycle": 0.5,
    "bus": 2.5,
    "truck": 3.0,
}

# COCO class IDs mapped to our 4 vehicle categories
COCO_VEHICLE_CLASSES = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}

# Adaptive signal timing bounds (seconds)
MIN_GREEN_TIME = 10
MAX_GREEN_TIME = 55
YELLOW_TIME = 3
BASE_CYCLE_TIME = 90
STARVATION_WAIT_LIMIT = 75  # seconds before forced priority boost
FIXED_TIMER_GREEN = 30      # baseline static controller green time

# Emergency preemption settings
PREEMPTION_DISTANCE_M = 350.0  # trigger green corridor within 350 meters

# Congestion arrival rates (vehicles per second per lane)
CONGESTION_RATES = {
    "low": 0.14,
    "medium": 0.32,
    "peak": 0.58,
}

LANES = ["N", "S", "E", "W"]
LANE_LABELS = {
    "N": "North",
    "S": "South",
    "E": "East",
    "W": "West",
}
