from .main import app

def main():
    """Entry point per uvicorn"""
    import uvicorn
    uvicorn.run(
        "vuska.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )

__all__ = ["app", "main"]
