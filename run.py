"""Single-command launcher for Real-Time Smart Traffic Management & Emergency Vehicle Routing."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)
