"""日翊大肚倉醫藥配送入口 - Python 伺服器（登入、權限、資料庫、多人即時同步）。

啟動：python main.py   →  http://localhost:8080
"""
import json
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend import auth, rules
from backend.store import COLLECTIONS, create_store

STATIC = Path(__file__).parent / "static"
MAX_DOC_BYTES = 1_048_000
MAX_REQUEST_BYTES = 6_000_000

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)
store = create_store()
limiter = auth.LoginLimiter()
PRIVATE = json.loads((Path(__file__).parent / "backend" / "private_data.json").read_text(encoding="utf-8"))
# cdn.jsdelivr.net / tessdata：掃描 PDF 的 OCR 元件；project-osrm：實際道路里程
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval' blob: https://cdn.jsdelivr.net; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; worker-src 'self' blob:; "
       "connect-src 'self' data: blob: https://router.project-osrm.org https://cdn.jsdelivr.net "
       "https://tessdata.projectnaptha.com; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")


def private_for(session):
    if session["role"] == "admin":
        return PRIVATE
    return {**PRIVATE, "freight": [], "history": []}  # 運費與歷史明細只給管理者


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "缺少 Content-Length"}, status_code=411)
        if int(length) > MAX_REQUEST_BYTES:
            return JSONResponse({"detail": "資料過大"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = CSP
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def current_user(request: Request):
    user = auth.read_token(request.headers.get("authorization", "").removeprefix("Bearer "))
    if not user:
        raise HTTPException(401, "請重新登入")
    return user


def check_ref(col: str, doc_id: str = "x"):
    if col not in COLLECTIONS or not doc_id or len(doc_id) > 1400 or "/" in doc_id:
        raise HTTPException(400, "參數錯誤")


class Login(BaseModel):
    identity: str
    password: str


@app.post("/api/login")
def login(body: Login, request: Request):
    # Cloud Run 會把真實來源 IP 附加在 X-Forwarded-For 最後一段
    ip = request.headers.get("x-forwarded-for", request.client.host).split(",")[-1].strip()
    if limiter.blocked(ip):
        raise HTTPException(429, "嘗試次數過多，請 5 分鐘後再試")
    session = auth.authenticate(body.identity, body.password)
    if not session:
        limiter.fail(ip)
        raise HTTPException(401, "身份或密碼錯誤，請重新輸入")
    return {"session": session, "token": auth.make_token(session), "private": private_for(session)}


class Sub(BaseModel):
    key: str
    col: str
    id: str | None = None
    date: str | None = None
    since: int = 0


class SyncRequest(BaseModel):
    subs: list[Sub]


@app.post("/api/sync")
def sync(body: SyncRequest, user=Depends(current_user)):
    results = {}
    for sub in body.subs[:20]:
        check_ref(sub.col, sub.id or "x")
        results[sub.key] = store.changes(sub.col, sub.since, sub.id, sub.date)
    return {"boot": store.boot, "results": results}


class DocRef(BaseModel):
    col: str
    id: str


@app.post("/api/get")
def get_doc(ref: DocRef, user=Depends(current_user)):
    check_ref(ref.col, ref.id)
    with store.lock:
        return {"data": store.get(ref.col, ref.id), "v": store.version(ref.col, ref.id)}


class Query(BaseModel):
    col: str
    start: str = ""
    end: str = ""
    limit: int = 200


@app.post("/api/query")
def query_ids(q: Query, user=Depends(current_user)):
    check_ref(q.col)
    return {"ids": store.ids_by_date(q.col, q.start, q.end, max(1, min(q.limit, 500)))}


class Batch(BaseModel):
    col: str
    ids: list[str]


@app.post("/api/get_many")
def get_many(body: Batch, user=Depends(current_user)):
    check_ref(body.col)
    docs, size = [], 0
    for doc_id in body.ids:
        data = store.get(body.col, doc_id)
        docs.append({"id": doc_id, "data": data})
        size += len(json.dumps(data, ensure_ascii=False).encode()) if data else 0
        if size > 12_000_000:
            break  # 剩下的由瀏覽器再要一次
    return {"docs": docs}


class Write(BaseModel):
    col: str
    id: str
    data: dict
    merge: bool = False


def apply_write(user, w: Write):
    """檢查權限、合併、寫入（呼叫端需持有 store.lock）。"""
    existing = store.get(w.col, w.id)
    try:
        data = rules.filter_write(user, w.col, w.id, existing, w.data, w.merge)
    except rules.Forbidden as exc:
        raise HTTPException(403, str(exc))
    doc = rules.merge(existing if w.merge else {}, data)
    if len(json.dumps(doc, ensure_ascii=False).encode()) > MAX_DOC_BYTES:
        raise HTTPException(413, "單筆資料超過 1MB")
    return {"data": doc, "v": store.put(w.col, w.id, doc)}


@app.post("/api/set")
def set_doc(w: Write, user=Depends(current_user)):
    check_ref(w.col, w.id)
    with store.lock:
        return apply_write(user, w)


class Commit(BaseModel):
    reads: list[dict]
    writes: list[Write]


@app.post("/api/commit")
def commit(body: Commit, user=Depends(current_user)):
    """交易：讀過的資料若已被別人改過，回 409 讓瀏覽器重讀再試。"""
    with store.lock:
        for r in body.reads:
            check_ref(r.get("col", ""), r.get("id", ""))
            if store.version(r["col"], r["id"]) != r.get("v"):
                raise HTTPException(409, "資料已更新")
        for w in body.writes:
            check_ref(w.col, w.id)
        return {"results": [apply_write(user, w) for w in body.writes]}


@app.post("/api/delete")
def delete_doc(ref: DocRef, user=Depends(current_user)):
    check_ref(ref.col, ref.id)
    with store.lock:
        try:
            rules.check_delete(user, ref.col, store.get(ref.col, ref.id))
        except rules.Forbidden as exc:
            raise HTTPException(403, str(exc))
        store.delete(ref.col, ref.id)
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
