import os
import uvicorn


def main() -> None:
    """Start the VeriClaim FastAPI server via Uvicorn."""
    host = os.environ.get("VERICLAIM_HOST", "0.0.0.0")
    port = int(os.environ.get("VERICLAIM_PORT", "8000"))
    reload_enabled = os.environ.get("VERICLAIM_RELOAD", "false").lower() == "true"
    uvicorn.run(
        "VeriClaim.backend.app:app",
        host=host,
        port=port,
        reload=reload_enabled,
    )


if __name__ == "__main__":
    main()
