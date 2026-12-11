"""Local HTTP server for the FraudGuard frontend."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import gzip
import io
import logging
from pathlib import Path
import tempfile
import uuid

import networkx as nx
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .modeling import DataError, NAMES, analyze, load_dataset, read_preview

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE = 1024 ** 3
CHUNK = 8 * 1024 ** 2
LOG = logging.getLogger(__name__)


class Session:
    def __init__(self, root):
        self.root = root
        self.uploads = {}
        self.pending = {}
        self.validation = None
        self.result = None
        self.data = None
        self.job = {"status": "idle"}

    def clear_analysis(self):
        self.validation = self.data = self.result = None
        self.job = {"status": "idle"}


@asynccontextmanager
async def lifespan(app):
    # Relative to the project so the dataset stays on the same drive as the folder.
    with tempfile.TemporaryDirectory(prefix="fraudguard-") as folder:
        app.state.folder = Path(folder)
        app.state.sessions = {}
        with ThreadPoolExecutor(max_workers=1) as executor:
            app.state.executor = executor
            yield


app = FastAPI(title="FraudGuard AI", lifespan=lifespan, docs_url="/api/docs",
              openapi_url="/api/openapi.json")


def get_session(sid):
    session = app.state.sessions.get(sid)
    if session is None:
        raise HTTPException(404, "The local session expired. Refresh the page.")
    return session


def idle(session):
    if session.job["status"] == "running":
        raise HTTPException(409, "Wait for the active job to finish.")


def get_kind(kind):
    if kind not in NAMES:
        raise HTTPException(404, "Unknown CSV role.")


@app.post("/api/sessions")
def create_session():
    sid = uuid.uuid4().hex
    folder = app.state.folder / sid
    folder.mkdir()
    app.state.sessions[sid] = Session(folder)
    return {"id": sid, "max_file": MAX_FILE, "chunk": CHUNK}


class Upload(BaseModel):
    name: str
    size: int


@app.post("/api/{sid}/files/{kind}")
async def begin(sid: str, kind: str, upload: Upload):
    get_kind(kind)
    session = get_session(sid)
    idle(session)
    if not upload.name.lower().endswith(".csv") or len(upload.name) > 255:
        raise HTTPException(400, "Choose a CSV file.")
    if not 0 < upload.size <= MAX_FILE:
        raise HTTPException(413, "CSV files must be nonempty and at most 1 GiB each.")
    pending = session.root / f"{kind}.pending.gz"
    pending.write_bytes(b"")
    session.pending[kind] = {"name": upload.name, "size": upload.size, "offset": 0, "path": pending}
    return {"offset": 0}


@app.put("/api/{sid}/files/{kind}")
async def append(sid: str, kind: str, offset: int, request: Request):
    session = get_session(sid)
    idle(session)
    entry = session.pending.get(kind)
    if not entry or entry["offset"] != offset:
        raise HTTPException(409, "The upload position changed. Select the file again.")
    payload = bytearray()
    async for part in request.stream():
        if len(payload) + len(part) > CHUNK + 65536:
            raise HTTPException(413, "Upload chunk exceeds the allowed size.")
        payload.extend(part)
    # A bounded read also limits how much any compressed chunk can expand.
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(payload)) as compressed:
            size = len(compressed.read(CHUNK + 1))
    except (OSError, EOFError) as exc:
        raise HTTPException(400, "Invalid compressed CSV chunk.") from exc
    if not 0 < size <= CHUNK or offset + size > entry["size"]:
        raise HTTPException(400, "The CSV chunk size does not match the upload.")
    if entry is not session.pending.get(kind) or entry["offset"] != offset:
        raise HTTPException(409, "The upload position changed. Select the file again.")
    idle(session)
    try:
        with entry["path"].open("ab") as stream:
            stream.write(payload)
    except OSError as exc:
        session.pending.pop(kind, None)
        entry["path"].unlink(missing_ok=True)
        raise HTTPException(507, "The temporary drive could not store the upload. Check available disk space.") from exc
    entry["offset"] += size
    return {"offset": entry["offset"]}


@app.post("/api/{sid}/files/{kind}/finish")
async def finish(sid: str, kind: str):
    session = get_session(sid)
    idle(session)
    entry = session.pending.get(kind)
    if not entry or entry["offset"] != entry["size"]:
        raise HTTPException(409, "Upload is incomplete.")
    try:
        preview = read_preview(entry["path"], kind)
    except (ValueError, OSError, EOFError) as exc:
        session.pending.pop(kind)
        entry["path"].unlink(missing_ok=True)
        raise HTTPException(422, str(exc)) from exc
    target = session.root / f"{kind}.csv.gz"
    entry["path"].replace(target)
    record = {"name": entry["name"], "size": entry["size"], **preview}
    session.uploads[kind] = record
    session.pending.pop(kind)
    session.clear_analysis()
    return record


@app.delete("/api/{sid}/files/{kind}")
async def remove(sid: str, kind: str):
    get_kind(kind)
    session = get_session(sid)
    idle(session)
    for suffix in (".csv.gz", ".pending.gz"):
        (session.root / (kind + suffix)).unlink(missing_ok=True)
    session.pending.pop(kind, None)
    session.uploads.pop(kind, None)
    session.clear_analysis()
    return {"removed": kind}


def run_job(session, job):
    def progress(message):
        session.job = {"status": "running", "message": message}

    try:
        if job == "validate":
            paths = {kind: session.root / f"{kind}.csv.gz" for kind in NAMES}
            session.data, session.validation = load_dataset(paths, session.uploads, progress)
            session.job = {"status": "complete", **session.validation}
        else:
            result = analyze(session.data, progress)
            result[0]["completed"] = datetime.now(timezone.utc).isoformat()
            session.result = result
            session.job = {"status": "complete", "analysis": result[0]}
    except DataError as exc:
        session.job = {"status": "error", "message": str(exc)}
    except Exception:
        LOG.exception("FraudGuard job failed")
        session.job = {"status": "error", "message": "Processing failed. Check the server window for details."}


@app.post("/api/{sid}/jobs/{job}")
async def start_job(sid: str, job: str):
    session = get_session(sid)
    idle(session)
    if job not in ("validate", "analyze"):
        raise HTTPException(404, "Unknown job.")
    if set(session.uploads) != set(NAMES):
        raise HTTPException(409, "Upload all three Elliptic CSV files first.")
    if job == "analyze" and session.data is None:
        raise HTTPException(409, "Validate the CSV files first.")
    if job == "validate":
        session.clear_analysis()
    session.job = {"status": "running", "message": "Starting job"}
    asyncio.get_running_loop().run_in_executor(app.state.executor, run_job, session, job)
    return session.job


@app.get("/api/{sid}/job")
def job_status(sid: str):
    return get_session(sid).job


def get_result(sid, model, variant):
    result = get_session(sid).result
    if result is None:
        raise HTTPException(409, "Run analysis first.")
    report, profiles, graphs, predictions = result
    run = next((r for r in report["runs"] if (r["model"], r["variant"]) == (model, variant)), None)
    if run is None:
        raise HTTPException(404, "Model variant unavailable.")
    return run, profiles, graphs, predictions[(model, variant)]


def filtered_predictions(profiles, scores, threshold, search, step, prediction, risk, community, sort):
    rows = profiles.loc[scores.index, ["time_step", "label", "community_id"]].assign(score=scores)
    rows["prediction"] = np.where(rows.score.ge(threshold), "Illicit", "Licit")
    rows["risk"] = np.where(rows.score.ge(.9), "High", np.where(rows.score.ge(.75), "Medium", "Low"))
    if search:
        rows = rows[rows.index.str.contains(search, regex=False, case=False)]
    if step:
        rows = rows[rows.time_step.eq(step)]
    if prediction:
        rows = rows[rows.prediction.eq(prediction)]
    if risk:
        rows = rows[rows.risk.eq(risk)]
    if community:
        rows = rows[rows.community_id.eq(community)]
    return rows.sort_values("score", ascending=sort == "asc", kind="stable")


@app.get("/api/{sid}/results")
def results(sid: str, model: str, variant: str, search: str = "", step: int = 0,
            prediction: str = "", risk: str = "", community: str = "", sort: str = "desc",
            page: int = 1, export: bool = False):
    run, profiles, _, scores = get_result(sid, model, variant)
    rows = filtered_predictions(profiles, scores, run["threshold"], search, step, prediction, risk, community, sort)
    if export:
        def csv():
            yield "transaction_id,time_step,known_label,community_id,score,prediction,risk\r\n"
            for pos in range(0, len(rows), 2000):
                yield rows.iloc[pos:pos + 2000].to_csv(header=False)
        return StreamingResponse(csv(), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="fraudguard-results.csv"'})
    start = (max(1, page) - 1) * 25
    items = [{"id": idx, "step": int(r.time_step), "community": r.community_id,
              "score": float(r.score), "prediction": r.prediction, "risk": r.risk,
              "known": "Unknown" if np.isnan(r.label) else "Illicit" if r.label == 1 else "Licit"}
             for idx, r in rows.iloc[start:start + 25].iterrows()]
    return {"total": len(rows), "items": items}


def node_info(node, profiles, scores, threshold):
    p = profiles.loc[node]
    score = float(scores.loc[node]) if node in scores.index else None
    return {"id": node, "step": int(p.time_step), "score": score,
            "flag": score >= threshold if score is not None else None, "community": p.community_id,
            "size": int(p.community_size), "in_degree": int(p.in_deg), "out_degree": int(p.out_deg),
            "rank": float(p.pagerank),
            "known": "Unknown" if np.isnan(p.label) else "Illicit" if p.label == 1 else "Licit"}


@app.get("/api/{sid}/network")
def network(sid: str, model: str, variant: str, node: str = "", step: int = 0):
    run, profiles, graphs, scores = get_result(sid, model, variant)
    if node and node not in profiles.index:
        raise HTTPException(404, "Transaction ID was not found.")
    if node and step and profiles.at[node, "time_step"] != step:
        raise HTTPException(422, "The selected transaction belongs to a different time step.")
    if not node:
        pool = profiles[profiles.time_step.eq(step)] if step else profiles.loc[scores.index]
        if pool.empty:
            raise HTTPException(404, "No transactions at the selected time step.")
        existing = scores.reindex(pool.index).dropna()
        flagged = existing[existing.ge(run["threshold"])]
        connected = flagged[pool.total_deg.reindex(flagged.index).ge(15)]
        candidates = flagged.index if len(flagged) else pool.index
        node = connected.idxmax() if len(connected) else pool.loc[candidates, "total_deg"].idxmax()
    graph = graphs[int(profiles.at[node, "time_step"])]
    neighbors = list(nx.bfs_tree(graph.to_undirected(as_view=True), node, depth_limit=2))[:36]
    view = graph.subgraph(neighbors)
    pos = nx.spring_layout(view, seed=42)
    nodes = [dict(node_info(n, profiles, scores, run["threshold"]),
                  x=float(pos[n][0]), y=float(pos[n][1])) for n in neighbors]
    indexes = {n: i for i, n in enumerate(neighbors)}
    return {"nodes": nodes, "edges": [[indexes[a], indexes[b]] for a, b in view.edges]}


@app.get("/api/{sid}/members")
def members(sid: str, model: str, variant: str, node: str, page: int = 1):
    run, profiles, _, scores = get_result(sid, model, variant)
    if node not in profiles.index:
        raise HTTPException(404, "Transaction ID was not found.")
    community = profiles.at[node, "community_id"]
    rows = profiles.index[profiles.community_id.eq(community)]
    start = (max(1, page) - 1) * 25
    return {"id": community, "total": len(rows),
            "items": [node_info(n, profiles, scores, run["threshold"]) for n in rows[start:start + 25]]}


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
