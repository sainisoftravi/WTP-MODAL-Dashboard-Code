import os
import sys
import asyncio
from typing import Optional
from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, StreamingResponse
import httpx
import websockets
import uvicorn

print("=" * 65)
print("  🚀 DUBAI WTP MICROSERVICE 3: WEB FRONTEND & UI GATEWAY")
print("=" * 65)

app = FastAPI(
    title="Dubai WTP Web Frontend",
    version="3.3.0"
)

# Cache Control Middleware for live editing
@app.middleware("http")
async def add_cache_control_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# Resolve static and template directories
base_dir = os.path.dirname(os.path.abspath(__file__))
# Look for static/templates in current dir, or fallback to root dir
static_dir = os.path.join(base_dir, "static")
if not os.path.exists(static_dir):
    static_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "static"))

templates_dir = os.path.join(base_dir, "templates")
if not os.path.exists(templates_dir):
    templates_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "templates"))

app.mount("/static", StaticFiles(directory=static_dir), name="static")
templates = Jinja2Templates(directory=templates_dir)

# API Backend Microservice Endpoint
API_BACKEND_URL = os.getenv("API_BACKEND_URL", "http://wtp-api-backend:8000")
API_WS_URL = os.getenv("API_WS_URL", "ws://wtp-api-backend:8000/ws")

# ----------------- UI PAGE ROUTES (MODULAR & ISOLATED) -----------------

@app.get("/", response_class=HTMLResponse)
async def get_overview(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"active_page": "overview"}
    )

@app.get("/stage1", response_class=HTMLResponse)
@app.get("/raw-water", response_class=HTMLResponse)
async def get_stage1(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="stage1.html",
        context={"active_page": "stage1"}
    )

@app.get("/stage2", response_class=HTMLResponse)
@app.get("/coagulation", response_class=HTMLResponse)
async def get_stage2(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="stage2.html",
        context={"active_page": "stage2"}
    )

@app.get("/sedimentation", response_class=HTMLResponse)
async def get_sedimentation(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="sedimentation.html",
        context={"active_page": "sedimentation"}
    )

@app.get("/stage3", response_class=HTMLResponse)
@app.get("/filtration", response_class=HTMLResponse)
async def get_stage3(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="stage3.html",
        context={"active_page": "stage3"}
    )

@app.get("/stage4", response_class=HTMLResponse)
@app.get("/supply", response_class=HTMLResponse)
async def get_stage4(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="stage4.html",
        context={"active_page": "stage4"}
    )

@app.get("/process", response_class=HTMLResponse)
@app.get("/monitoring", response_class=HTMLResponse)
async def get_process_monitoring(request: Request):
    stage = request.query_params.get("stage", "tank1").lower().strip()
    if stage in ("tank2", "stage2", "coagulation"):
        return templates.TemplateResponse(request=request, name="stage2.html", context={"active_page": "stage2"})
    elif stage in ("sedimentation", "sed", "valve"):
        return templates.TemplateResponse(request=request, name="sedimentation.html", context={"active_page": "sedimentation"})
    elif stage in ("tank3", "stage3", "filtration"):
        return templates.TemplateResponse(request=request, name="stage3.html", context={"active_page": "stage3"})
    elif stage in ("tank4", "stage4", "supply"):
        return templates.TemplateResponse(request=request, name="stage4.html", context={"active_page": "stage4"})
    return templates.TemplateResponse(request=request, name="stage1.html", context={"active_page": "stage1"})

@app.get("/admin", response_class=HTMLResponse)
@app.get("/config", response_class=HTMLResponse)
@app.get("/configuration", response_class=HTMLResponse)
@app.get("/asset_manager", response_class=HTMLResponse)
async def get_admin_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={"active_page": "admin"}
    )

# ----------------- REVERSE PROXY TO API BACKEND MICROSERVICE -----------------

client = httpx.AsyncClient(base_url=API_BACKEND_URL, timeout=10.0)

@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_api(request: Request, path: str):
    url = httpx.URL(path=f"/api/{path}", query=request.url.query.encode("utf-8"))
    req_body = await request.body()
    headers = dict(request.headers)
    headers.pop("host", None)

    try:
        rp_resp = await client.request(
            method=request.method,
            url=url,
            headers=headers,
            content=req_body
        )
        return Response(
            content=rp_resp.content,
            status_code=rp_resp.status_code,
            headers=dict(rp_resp.headers)
        )
    except httpx.ConnectError:
        return Response(
            content='{"error": "API backend microservice is currently reconnecting..."}',
            status_code=503,
            media_type="application/json"
        )
    except Exception as e:
        return Response(
            content=f'{{"error": "{str(e)}"}}',
            status_code=500,
            media_type="application/json"
        )

# Proxy WebSocket /ws to api-backend /ws
@app.websocket("/ws")
async def proxy_websocket(client_ws: WebSocket):
    await client_ws.accept()
    try:
        async with websockets.connect(API_WS_URL) as backend_ws:
            async def forward_to_client():
                async for message in backend_ws:
                    await client_ws.send_text(message)

            async def forward_to_backend():
                while True:
                    data = await client_ws.receive_text()
                    await backend_ws.send(data)

            await asyncio.gather(forward_to_client(), forward_to_backend())
    except WebSocketDisconnect:
        pass
    except Exception:
        pass

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    host = os.getenv("HOST", "0.0.0.0")
    print(f"🌐 Starting Dubai WTP Web Frontend on {host}:{port}")
    uvicorn.run("app:app", host=host, port=port, reload=False)
