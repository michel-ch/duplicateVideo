# duplicateVideo — Master flux table (single source of truth)

Every Mermaid view in this directory is a **filtered view** of this table. Component ids (`C#`)
and flux ids (`F#`) are stable and global — the same id means the same thing in every diagram.

Views:

| View | File | Fluxes |
|---|---|---|
| L0 context | `L0-context.mmd` | perimeter-level grouping of all fluxes |
| User-facing runtime | `runtime-user.mmd` | F1–F12, F25, F35, F36, F41, F42 |
| Scan pipeline | `scan-pipeline.mmd` | F13–F26, F30 |
| Ops / lifecycle / deletion / infra | `ops-lifecycle.mmd` | F9, F11 (control side), F27–F29, F31–F34, F37–F40, F43 |

## Perimeters

- **P1 User host** — browser (SPA at :3000 dev / :9000 prod), host filesystem with video tree + per-scan-root `.duplicate_trash/`.
- **P2 Application runtime** — FastAPI uvicorn :9000, lifespan startup, BackgroundTasks `run_scan_pipeline`, ConnectionManager WS hub, in-memory scan_control/error_log/GPUInfo. One Docker container in prod.
- **P3 Persistence & tooling** — SQLite DB (`./data/duplicate_detector.db`, bind-mounted), `thumbnails/` (bind-mounted), ffmpeg/ffprobe subprocesses, optional NVIDIA GPU.

## Components

| Id | Name | Perimeter |
|---|---|---|
| C1 | Browser SPA (React 19/RR7) | P1 |
| C2 | Vite dev server (proxy /api+/thumbnails, ws:true, dev-only) | P1 |
| C3 | User videos tree | P1 |
| C4 | `.duplicate_trash/` | P1 |
| C5 | FastAPI app main.py | P2 |
| C6 | Lifespan startup | P2 |
| C7 | Scan router | P2 |
| C8 | Duplicates router | P2 |
| C9 | Actions router | P2 |
| C10 | BackgroundTasks pipeline `run_scan_pipeline` | P2 |
| C11 | ConnectionManager WS hub | P2 |
| C12 | scan_control events | P2 |
| C13 | error_log ring buffer deque(200) | P2 |
| C14 | gpu_detector GPUInfo singleton | P2 |
| C15 | Discovery / head-tail hash (scanner.py) | P2 |
| C16 | Metadata service (ffprobe wrapper) | P2 |
| C17 | Hasher / thumbnailer | P2 |
| C18 | Audio fingerprint | P2 |
| C19 | Comparator (union-find + optional FAISS) | P2 |
| C20 | Quality scorer | P2 |
| C21 | File manager trash/undo | P2 |
| C22 | SQLite DB file | P3 |
| C23 | thumbnails/ dir | P3 |
| C24 | ffmpeg/ffprobe subprocess | P3 |
| C25 | NVIDIA GPU (optional) | P3 |
| C26 | /media:ro mount (SCAFFOLDED — commented out in docker-compose.yml:12-13) | P3 |

Not present (never invent): auth/OIDC, CI/CD, secrets manager, APM/external monitoring, message broker, cache server.

## Fluxes

| F# | Name | Category | Path | Protocol | Evidence |
|---|---|---|---|---|---|
| F1 | SPA page load dev | runtime | C1→C2→C5 | HTTP | frontend/vite.config.ts:10,15 |
| F2 | SPA page load prod (StaticFiles+SPA fallback) | runtime | C1→C5 | HTTP | backend/main.py:109-125 |
| F3 | Dashboard poll /api/scans + /api/stats every 1.5s | runtime | C1→C5 | HTTP/JSON | frontend/src/pages/Dashboard.tsx:100-103 |
| F4 | GPU status once on mount GET /api/gpu-status | runtime | C1→C5 | HTTP | backend/main.py:132-147 |
| F5 | Filesystem picker GET /api/browse | runtime | C1→C5 | HTTP | backend/api/scan.py:1281-1325 |
| F6 | Start/queue scan POST /api/scan | runtime | C1→C5→C10 | HTTP→BackgroundTask | backend/api/scan.py:1010-1036 |
| F7 | WS connect+replay /api/scan/{id}/ws | runtime | C1→C5 | WS | backend/api/scan.py:1230-1268; frontend/src/hooks/useWebSocket.ts:7,36 |
| F8 | WS progress throttled ≥0.5% | runtime | C10→C11→C1 | WS JSON | backend/api/scan.py:336-343; backend/api/websocket.py:27-40 |
| F9 | error_log broadcast | monitoring | C10→C13→C11→C1 | WS JSON | backend/services/error_log.py:44-65 |
| F10 | WS keep-alive ping/pong | runtime | C1↔C5 | WS text | backend/api/scan.py:1263-1266 |
| F11 | Pause/Resume/Stop | runtime | C1→C5→C12 | HTTP→asyncio.Event | backend/api/scan.py:1050-1148 |
| F12 | Delete scan / clear history (file_cache preserved) | data | C1→C5→C22 | HTTP→SQL | backend/api/scan.py:1168-1225 |
| F13 | Discover files os.walk | runtime | C10→C3 | FS read | backend/services/scanner.py:61-89 |
| F14 | Cache lookup 500-path chunks | data | C10→C22 | SQL | backend/api/scan.py:198-237 |
| F15 | Head/tail blake2b 64KiB, commit per 64-file chunk | data | C10→C3, →C22 | FS+SQL | backend/services/scanner.py:19-44; backend/api/scan.py:244-270 |
| F16 | Metadata ffprobe (misses only), commit per batch | runtime | C10→C24, →C22 | subprocess | backend/services/metadata.py:13-46; backend/api/scan.py:424-463 |
| F17 | Thumbnail extract | runtime | C10→C24→C23 JPG | subprocess+FS | backend/services/hasher.py:557-643; backend/main.py:101-105 |
| F18 | GPU hwaccel (OPTIONAL) -hwaccel cuda | runtime | C24↔C25 | CUDA/NVDEC | backend/services/hasher.py:228-264; docker-compose.yml:17-30 |
| F19 | Byte-identical fast-path clustering (in-memory) | runtime | C10 | n/a | backend/api/scan.py:484-511 |
| F20 | pHash compute stage 3 (PHASH_VERSION=3) | runtime | C10→C24→C22 | subprocess+SQL | backend/services/hasher.py:359-458,498-553; backend/api/scan.py:577-618 |
| F21 | Aggregate hash, flush per 256 rows | data | C10→C22 | SQL | backend/services/hasher.py:657-685; backend/api/scan.py:659-696 |
| F22 | Audio FP middle 60s RMS (AUDIO_FP_VERSION=2) | runtime | C10→C24→C22 | subprocess pipe+SQL | backend/services/audio_fingerprint.py:47-80; backend/api/scan.py:786-817 |
| F23 | Comparator pHash+audio, FAISS prescreen groups ≥16 | runtime | C10 in-proc | n/a | backend/services/comparator.py:26,99-144,181-244 |
| F24 | Save groups+scoring | data | C10→C22 | SQL | backend/api/scan.py:868-899 |
| F25 | Scan-complete WS | runtime | C10→C11→C1 | WS | backend/api/scan.py:911-918 |
| F26 | End-of-scan cache sweep DELETE stale rows | data | C10→C22 | SQL | backend/api/scan.py:920-933 |
| F27 | Lifespan init_db create_all+migrate | data | C6→C22 | SQL DDL | backend/main.py:66-77; backend/models/database.py:19-55 |
| F28 | Lifespan orphan recovery active→stopped | data | C6→C22 | SQL | backend/main.py:37-62 |
| F29 | Lifespan GPU detect (spawns nvidia-smi/ffmpeg) | runtime | C6→C14 | subprocess | backend/main.py:71-76 |
| F30 | Crash-safe batch commits (abstraction over F15/F16/F20/F21/F22) | data | C10→C22 | SQL | backend/api/scan.py:269-270,463,618,696,817 |
| F31 | Delete to trash shutil.move | data | C1→C5→C21→C3/C4 →C22 | HTTP+FS+SQL | backend/api/actions.py:25-75; backend/services/file_manager.py:29-60 |
| F32 | Permanent delete os.remove | data | C1→C5→C21→C3→C22 | HTTP+FS+SQL | backend/api/actions.py:43-44 |
| F33 | Auto-clean bulk delete | data | C1→C5→C21+C22 | HTTP+FS+SQL | backend/api/actions.py:78-162 |
| F34 | Undo deletion (trash→original) | data | C1→C5→C21→C4→C3→C22 | HTTP+FS+SQL | backend/api/actions.py:313-346 |
| F35 | Settings GET/PUT in-memory only | secrets-config | C1→C5 | HTTP | backend/api/actions.py:223-273 |
| F36 | Thumbnails served GET /thumbnails/* | runtime | C1→C5→C23 | HTTP | backend/main.py:101-105 |
| F37 | Docker bind mount ./data ↔ C22 | data | host↔C22 | bind mount | docker-compose.yml:8,10 |
| F38 | Docker bind mount ./thumbnails ↔ C23 | data | host↔C23 | bind mount | docker-compose.yml:11 |
| F39 | /media:ro mount (SCAFFOLDED, commented) | data | C26→C3 | bind mount | docker-compose.yml:12-13 |
| F40 | NVIDIA passthrough (OPTIONAL) host driver→C25 | runtime | host→C25 | device passthrough | docker-compose.yml:6-7,17-30; Dockerfile:11 |
| F41 | CORS dev origins :3000/:5173 on C5 | secrets-config | C1→C5 | HTTP preflight | backend/main.py:88-94 |
| F42 | WS reconnect 2s backoff | runtime | C1 | WS | frontend/src/hooks/useWebSocket.ts:63-71 |
| F43 | Queue gate — next queued scan on terminal status | runtime | C10→C22 | in-proc+SQL | backend/api/scan.py:960-1005 |
