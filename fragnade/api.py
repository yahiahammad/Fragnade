"""HTTP API (under /api) and the built React app (everything else)."""
import re
from pathlib import Path
from typing import Literal, Optional

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr

from fragnade import db, discovery, fetch, service
from fragnade.network import allowed_hosts

app = FastAPI(title="Fragnade")
db.init()
DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
Status = Optional[Literal["owned", "wishlist"]]


@app.middleware("http")
async def local_only(request: Request, call_next):
    """Accept localhost and the explicitly selected LAN interface. The Host check stops DNS rebinding;
    the custom header on writes can't be sent cross-site without a CORS preflight, which is never allowed."""
    host = re.match(r"^(\[[^\]]*\]|[^:]*)", request.headers.get("host") or "").group(1)
    if host not in allowed_hosts():
        return JSONResponse({"detail": "Fragnade only answers on localhost or its configured LAN address."}, status_code=403)
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD") and request.headers.get("x-fragnade") != "1":
        return JSONResponse({"detail": "Missing X-Fragnade header."}, status_code=403)
    return await call_next(request)


@app.exception_handler(ValueError)
async def bad_request(_: Request, e: ValueError):
    return JSONResponse({"detail": str(e)}, status_code=400)


@app.exception_handler(KeyError)
async def not_found(_: Request, e: KeyError):
    return JSONResponse({"detail": f"Not found: {e.args[0] if e.args else ''}"}, status_code=404)


def _job(j):
    return dict(j)  # a snapshot: the worker keeps updating the original


class AddReq(BaseModel):
    url: str
    status: Status = None


class FindOnlineReq(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    brand: str = Field(default="", max_length=100)
    refresh: bool = False


class WearReq(BaseModel):
    key: str
    worn_on: Optional[str] = None
    occasion: Optional[str] = None
    note: Optional[str] = None


class ShelfReq(BaseModel):
    status: Status = None
    rating: Optional[float] = Field(None, ge=1, le=5)
    bottle_ml: Optional[float] = Field(None, ge=0)
    fill_pct: Optional[float] = Field(None, ge=0, le=100)
    price: Optional[float] = Field(None, ge=0)
    currency: Optional[str] = None
    purchased_on: Optional[str] = None
    tags: Optional[list[str]] = None
    note: Optional[str] = None


# ---- adding and finding ----


class SourceReq(BaseModel):
    fragrantica_enabled: Optional[bool] = None
    tavily_api_key: Optional[SecretStr] = None
    tavily_keyless: bool = False


@app.get("/api/sources")
def sources():
    return {"fragrantica_enabled": fetch.fragrantica_enabled(), "parfumo_enabled": True,
            "discovery_enabled": discovery.enabled(), "discovery_usage": discovery.usage(),
            "discovery_mode": ("account" if discovery.api_key() else "keyless") if discovery.enabled() else "off"}


@app.patch("/api/sources")
def update_sources(req: SourceReq, request: Request):
    # In LAN mode phones may use the collection, but only this computer may change the search key or fetching.
    # The TCP peer address is checked (not the Host header); this computer reaches its own LAN address from that address.
    peer = request.client.host if request.client else ""
    if peer not in ("127.0.0.1", "::1", (request.scope.get("server") or ("",))[0]):
        raise HTTPException(403, "Search and source settings can only be changed on the computer running Fragnade.")
    if req.tavily_keyless and req.tavily_api_key is not None:
        raise ValueError("Choose either keyless search or an account key.")
    if req.tavily_api_key is not None:
        discovery.set_api_key(req.tavily_api_key.get_secret_value())
    elif req.tavily_keyless:
        discovery.set_api_key("", keyless=True)
    if req.fragrantica_enabled is not None:
        fetch.set_fragrantica_enabled(req.fragrantica_enabled)
    return sources()

@app.post("/api/add")
def add(req: AddReq):
    fetch.site(req.url)  # reject foreign links before queueing
    return _job(fetch.submit(f"Adding {req.url}", service.add_url, req.url, req.status))


@app.post("/api/import")
async def import_file(file: UploadFile = File(...), status: str = Form("")):
    raw = await file.read(20_000_001)  # never hold more than the limit in memory
    if len(raw) > 20_000_000:
        raise ValueError("That file is too big for a saved perfume page.")
    return service.import_html(raw.decode("utf-8", errors="replace"), status or None)


@app.get("/api/find")
def find(q: str = Query(min_length=2, max_length=200), brand: str = Query(default="", max_length=100)):
    return service.find(q, brand)


@app.post("/api/find/online")
def find_online(req: FindOnlineReq):
    if not req.query.strip():
        raise ValueError("Enter a fragrance name.")
    return _job(fetch.submit(f"Searching for {req.query}", service.find_online, req.query, req.brand, req.refresh))


@app.get("/api/jobs/{job_id}")
def job(job_id: int):
    if job_id not in fetch.JOBS:
        raise KeyError(job_id)
    return _job(fetch.JOBS[job_id])


@app.get("/api/jobs")
def jobs():
    return [_job(j) for j in list(fetch.JOBS.values())[-20:]][::-1]


# ---- perfumes and shelf ----

@app.get("/api/collection")
def collection(status: Literal["owned", "wishlist"] = "owned"):
    return service.shelf(status)


@app.get("/api/perfumes/{key:path}/check")
def check(key: str):
    return service.check(key)


@app.post("/api/perfumes/{key:path}/refresh")
def refresh(key: str):
    p = service.detail(key)
    return _job(fetch.submit(f"Refreshing {p['name']}", service.add_url, p["url"], None, True))


@app.post("/api/perfumes/{key:path}/parfumo")
def parfumo_answer(key: str, accept: bool = Body(..., embed=True)):
    return _job(fetch.submit("Linking Parfumo ratings", service.answer_parfumo, key, accept))


@app.post("/api/perfumes/{key:path}/fragrantica")
def fragrantica_answer(key: str, accept: bool = Body(..., embed=True)):
    service.detail(key)
    return _job(fetch.submit("Linking Fragrantica details", service.answer_fragrantica, key, accept))


@app.get("/api/perfumes/{key:path}")
def perfume(key: str):
    return service.detail(key)


@app.patch("/api/shelf/{key:path}")
def update_shelf(key: str, req: ShelfReq):
    fields = req.model_dump(exclude_unset=True)
    with db.connect() as c:
        if not db.get(c, key):
            raise KeyError(key)
        on_shelf = c.execute("SELECT 1 FROM shelf WHERE key=?", (key,)).fetchone()
        if not on_shelf and not fields.get("status"):
            raise ValueError("Add it to your collection or wishlist first.")
        db.set_shelf(c, key, **fields)
    return service.detail(key)


@app.delete("/api/shelf/{key:path}")
def remove_from_shelf(key: str):
    with db.connect() as c:
        c.execute("DELETE FROM shelf WHERE key=?", (key,))
    return {"ok": True}


# ---- views ----

@app.get("/api/recommendations")
def recommendations(mode: Literal["like", "different"] = "like", seed: Optional[str] = None):
    return service.recommendations(mode, seed)


@app.get("/api/insights")
def insights():
    return service.insights()


@app.get("/api/layering")
def layering():
    return service.layering()


@app.get("/api/today")
def today(season: Optional[Literal["winter", "spring", "summer", "fall"]] = None, time: Optional[Literal["day", "night"]] = None,
          temp: Optional[float] = None, occasion: Optional[Literal["office", "date", "evening", "sport", "casual"]] = None,
          lat: Optional[float] = None):
    return service.wear_today(season, time, temp, occasion, lat)


@app.post("/api/wears")
def add_wear(req: WearReq):
    return service.log_wear(req.key, req.worn_on, req.occasion, req.note)


@app.get("/api/wears")
def list_wears(limit: int = Query(60, ge=1)):
    return service.wears(min(limit, 500))


@app.delete("/api/wears/{wear_id}")
def delete_wear(wear_id: int):
    with db.connect() as c:
        c.execute("DELETE FROM wears WHERE id=?", (wear_id,))
    return {"ok": True}


# ---- the React app ----

if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    file = (DIST / path).resolve()
    if path and file.is_file() and DIST.resolve() in file.parents:
        return FileResponse(file)
    if (DIST / "index.html").exists():
        return FileResponse(DIST / "index.html")
    return JSONResponse({"detail": "Frontend not built yet: run `python run.py`."}, status_code=503)
