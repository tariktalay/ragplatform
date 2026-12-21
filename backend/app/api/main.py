from fastapi import FastAPI

app = FastAPI(title="Belge Analiz", docs_url=None, redoc_url=None)


@app.get("/api/health")
async def health():
    return {"ok": True}
