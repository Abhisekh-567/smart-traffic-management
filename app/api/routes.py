"""REST API endpoints for traffic control, emergency routing, YOLOv8 vision, and benchmarks."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.config import UPLOAD_DIR
from app.core.simulator import TrafficSimulationEngine, run_benchmark_comparison
from app.core.vision import TrafficVisionAnalyzer

router = APIRouter(prefix="/api", tags=["traffic"])

# Shared singletons initialized by app.main
engine = TrafficSimulationEngine()
vision_analyzer = TrafficVisionAnalyzer(model_name="yolov8n.pt")


class SimConfigRequest(BaseModel):
    congestion_level: Optional[str] = None
    running: Optional[bool] = None


class SignalOverrideRequest(BaseModel):
    intersection_id: str
    lane: Optional[str] = None  # "N", "S", "E", "W", or None to clear override


class EmergencyDispatchRequest(BaseModel):
    origin_id: str = "I1"
    destination_id: str = "I9"
    vehicle_type: str = "ambulance"
    algorithm: str = "astar"


@router.get("/health")
def health_check() -> dict:
    return {"status": "online", "tick": engine.tick_count}


@router.get("/state")
def get_simulation_state() -> dict:
    return engine.get_state()


@router.post("/simulation/config")
def update_simulation_config(payload: SimConfigRequest) -> dict:
    if payload.congestion_level is not None:
        if payload.congestion_level not in ("low", "medium", "peak"):
            raise HTTPException(status_code=400, detail="Invalid congestion_level")
        engine.set_congestion(payload.congestion_level)
    if payload.running is not None:
        engine.running = payload.running
    return {
        "congestion_level": engine.congestion_level,
        "running": engine.running,
    }


@router.post("/signal/override")
def override_signal(payload: SignalOverrideRequest) -> dict:
    ctrl = engine.intersections.get(payload.intersection_id)
    if ctrl is None:
        raise HTTPException(status_code=404, detail="Intersection not found")
    ctrl.set_manual_override(payload.lane)
    return ctrl.to_dict()


@router.post("/emergency/dispatch")
def dispatch_emergency_vehicle(payload: EmergencyDispatchRequest) -> dict:
    try:
        ev = engine.dispatch_emergency(
            origin_id=payload.origin_id,
            destination_id=payload.destination_id,
            vehicle_type=payload.vehicle_type,
            algorithm=payload.algorithm,
        )
        return ev.to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/emergency/clear")
def clear_emergency_vehicles() -> dict:
    engine.clear_emergencies()
    return {"cleared": True}


@router.get("/benchmark")
def get_benchmark_results() -> dict:
    return run_benchmark_comparison(steps=180)


@router.post("/vision/analyze")
async def analyze_traffic_media(file: UploadFile = File(...)) -> dict:
    filename = file.filename or "upload.jpg"
    suffix = Path(filename).suffix.lower()
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    if suffix in (".mp4", ".avi", ".mov", ".mkv", ".webm"):
        temp_path = UPLOAD_DIR / f"temp_{filename}"
        temp_path.write_bytes(raw)
        try:
            return vision_analyzer.analyze_video_file(temp_path)
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
    else:
        try:
            return vision_analyzer.analyze_image_bytes(raw)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
