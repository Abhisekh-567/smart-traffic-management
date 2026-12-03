# Real-Time Smart Traffic Management & Emergency Vehicle Routing

**Submitted by:** Abhishek Kumar Thakur (2311010)  
**Supervisor:** Ms. Himanshi Dhayal  
**Institution:** University Institute of Engineering and Technology (MDU, Rohtak)

## Overview
An intelligent traffic control and emergency vehicle preemption system combining:
- **YOLOv8 + OpenCV** real-time vehicle detection, lane ROI counting, and **PCU (Passenger Car Unit)** density scoring.
- **Adaptive Signal Controller** with proportional green-time allocation, min/max bounds, starvation prevention, and manual/emergency overrides.
- **Emergency Vehicle Routing & Green Corridor Engine** using **NetworkX** (Dijkstra & A* pathfinding) and GPS tracking on an interactive **Leaflet.js** map.
- **FastAPI + WebSocket** real-time backend and interactive control dashboard with **Chart.js** analytics and Fixed-Timer vs Adaptive benchmarking.

## Quick Start (Single Command)

```bash
# Activate virtual environment (Windows)
.venv\Scripts\python.exe run.py
```

Or simply double-click `start.bat`.  
Open your browser at: `http://127.0.0.1:8000`

## Running Tests

```bash
.venv\Scripts\python.exe -m pytest -v
```
