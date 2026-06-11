# duplicateVideo — Infrastructure flux diagrams (companion document)

Companion to `infrastructure-flux.drawio` (4 pages) and the Mermaid sources in `mmd/`. The
authoritative model is `mmd/master-flux-table.md`: every page is a **filtered view** of that
table, and the `F#` / `C#` ids used here are stable and global — the same id means the same
thing on every page, in every `.mmd`, and in this document.

`duplicateVideo` is a self-hosted tool that scans a local video library, detects duplicates by
perceptual hash + audio fingerprint, ranks them by quality, and offers safe deletion (trash +
undo). Everything runs in **one FastAPI/uvicorn process** on `:9000`: HTTP API, WebSocket
progress, the BackgroundTask scan pipeline, and all `ffmpeg`/`ffprobe` subprocess fan-out.
State lives in a local SQLite file and a `thumbnails/` directory. The set is split into four
views because one canvas cannot serve all audiences: an **L0 context** page for orientation, a
**Runtime (user)** page for the browser-to-API/WS surface, a **Scan pipeline** page for the
stage-by-stage background pipeline, and an **Ops & lifecycle** page for startup, deletion,
control signals, and Docker wiring. Dev vs prod: in dev the SPA is served by Vite on `:3000`
which proxies `/api` + `/thumbnails` to `:9000` (F1); in prod FastAPI serves the built SPA
itself via StaticFiles + SPA fallback (F2), and Docker bind-mounts `./data` and `./thumbnails`
(F37/F38) with optional NVIDIA passthrough (F40).

## View index

| Page | Audience | Fluxes |
|---|---|---|
| 1 — L0 Context | everyone (orientation) | perimeter-level grouping of all fluxes |
| 2 — Runtime (user) | frontend / API devs | F1–F12, F25, F35, F36, F41, F42 |
| 3 — Scan pipeline | backend / pipeline devs | F13–F26, F30 |
| 4 — Ops & lifecycle | operators / maintainers | F9, F11, F27–F29, F31–F34, F37–F40, F43 |

## Perimeters

| Id | Perimeter | Contents |
|---|---|---|
| P1 | User host | browser (SPA at :3000 dev / :9000 prod), host filesystem with video tree + per-scan-root `.duplicate_trash/` |
| P2 | Application runtime | FastAPI uvicorn :9000, lifespan startup, BackgroundTasks `run_scan_pipeline`, ConnectionManager WS hub, in-memory scan_control / error_log / GPUInfo. One Docker container in prod |
| P3 | Persistence & tooling | SQLite DB (`./data/duplicate_detector.db`, bind-mounted), `thumbnails/` (bind-mounted), ffmpeg/ffprobe subprocesses, optional NVIDIA GPU |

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

## Fluxes F1–F43

The one-liner of each entry appears verbatim in the description panel of every diagram page
that shows the flux (evidence pointers are kept here only).

**F1** — Dev page load: browser loads the SPA from Vite :3000, which proxies /api and /thumbnails to FastAPI :9000 (HTTP). Runtime, C1→C2→C5, per page load in dev. (evidence: frontend/vite.config.ts:10,15)

**F2** — Prod page load: FastAPI serves frontend/dist via StaticFiles with SPA fallback on :9000. Runtime, C1→C5, per page load in prod. (evidence: backend/main.py:109-125)

**F3** — Dashboard polls /api/scans + /api/stats every 1.5 s for structural changes (HTTP/JSON). Runtime, C1→C5, every 1.5 s while the Dashboard is open. (evidence: frontend/src/pages/Dashboard.tsx:100-103)

**F4** — GPU status fetched once on mount via GET /api/gpu-status. Runtime, C1→C5, once per Dashboard mount. (evidence: backend/main.py:132-147)

**F5** — Filesystem picker calls GET /api/browse to list directories. Runtime, C1→C5(C7), on user interaction. (evidence: backend/api/scan.py:1281-1325)

**F6** — POST /api/scan starts or queues a scan; the router launches run_scan_pipeline as a BackgroundTask. Runtime, C1→C5→C10, HTTP then in-process task, on user action. (evidence: backend/api/scan.py:1010-1036)

**F7** — Browser opens /api/scan/{id}/ws; on connect the server sends current state and replays the error-log backlog (WS). Runtime, C1→C5, one socket per watched scan. (evidence: backend/api/scan.py:1230-1268; frontend/src/hooks/useWebSocket.ts:7,36)

**F8** — Pipeline pushes progress over WS via ConnectionManager, throttled to 0.5% increments. Runtime, C10→C11→C1, WS JSON, continuous during a scan. (evidence: backend/api/scan.py:336-343; backend/api/websocket.py:27-40)

**F9** — Per-file failures go to the error_log ring buffer (200) and are broadcast as error_log WS messages. Monitoring, C10→C13→C11→C1, WS JSON, per failure. (evidence: backend/services/error_log.py:44-65)

**F10** — WS keep-alive ping/pong text frames. Runtime, C1↔C5, WS text, periodic. (evidence: backend/api/scan.py:1263-1266)

**F11** — Pause/Resume/Stop endpoints set in-memory asyncio.Events checked between pipeline batches. Runtime, C1→C5→C12 (gating C10), HTTP then asyncio.Event, on user action. (evidence: backend/api/scan.py:1050-1148)

**F12** — Delete one scan or clear history: raw SQL DELETEs (video_files, duplicate_groups, scan_jobs); file_cache preserved. Data, C1→C5→C22, HTTP→SQL, on user action. (evidence: backend/api/scan.py:1168-1225)

**F13** — Discovery walks root_path (os.walk) for VIDEO_EXTENSIONS files. Runtime, C10→C3, FS read, once per scan (stage 1). (evidence: backend/services/scanner.py:61-89)

**F14** — Bulk FileCache lookup in 500-path chunks; hits skip stages 2-4b. Data, C10→C22, SQL, once per scan (stage 1.5). (evidence: backend/api/scan.py:198-237)

**F15** — Head/tail blake2b hash of first+last 64 KiB; backfill committed per 64-file chunk. Data, C10→C3 then →C22, FS+SQL, per miss/backfill file. (evidence: backend/services/scanner.py:19-44; backend/api/scan.py:244-270)

**F16** — ffprobe metadata for cache misses only; committed per batch. Runtime, C10→C24 then →C22, subprocess, per miss (stage 2). (evidence: backend/services/metadata.py:13-46; backend/api/scan.py:424-463)

**F17** — Thumbnail extraction via ffmpeg, JPG written to thumbnails/. Runtime, C10→C24→C23, subprocess+FS, per miss (stage 2). (evidence: backend/services/hasher.py:557-643; backend/main.py:101-105)

**F18** — Optional GPU decode (-hwaccel cuda / CUVID) when an NVIDIA GPU is detected. Runtime, C24↔C25, CUDA/NVDEC, per ffmpeg invocation when available. (evidence: backend/services/hasher.py:228-264; docker-compose.yml:17-30)

**F19** — Byte-identical fast-path: videos sharing (file_size, head_tail_xxh3) cluster in-memory; followers inherit the representative's outputs. Runtime, inside C10, no I/O edge (stage 2.5). (evidence: backend/api/scan.py:484-511)

**F20** — pHash stage: frame extraction + letterbox strip + imagehash.phash; gated by PHASH_VERSION=3. Runtime, C10→C24→C22, subprocess+SQL, per pre-screened candidate (stage 3). (evidence: backend/services/hasher.py:359-458,498-553; backend/api/scan.py:577-618)

**F21** — Aggregate 256-bit per-bit-majority hash cached to FileCache; flushed every 256 rows. Data, C10→C22, SQL, per hashed video. (evidence: backend/services/hasher.py:657-685; backend/api/scan.py:659-696)

**F22** — Audio fingerprint: middle 60 s decoded to 8 kHz mono PCM, 64-point RMS profile; AUDIO_FP_VERSION=2. Runtime, C10→C24→C22, subprocess pipe+SQL, per candidate (stage 4b). (evidence: backend/services/audio_fingerprint.py:47-80; backend/api/scan.py:786-817)

**F23** — Comparator: duration grouping, pHash union-find, audio fallback; FAISS binary prescreen for groups of 16+. Runtime, in-process in C10/C19, once per scan (stage 5). (evidence: backend/services/comparator.py:26,99-144,181-244)

**F24** — Duplicate groups + quality scores + wasted-space saved to SQLite. Data, C10(C19→C20)→C22, SQL, once per scan. (evidence: backend/api/scan.py:868-899)

**F25** — Scan-complete WS message fan-out to subscribers. Runtime, C10→C11→C1, WS, once per scan end. (evidence: backend/api/scan.py:911-918)

**F26** — End-of-scan sweep DELETEs stale file_cache rows under the scanned root. Data, C10→C22, SQL, once per successful scan. (evidence: backend/api/scan.py:920-933)

**F27** — Lifespan init_db: create_all + idempotent ALTER TABLE column migration. Data, C6→C22, SQL DDL, once per process start. (evidence: backend/main.py:66-77; backend/models/database.py:19-55)

**F28** — Lifespan orphan recovery flips active ScanJobs to stopped after a crash. Data, C6→C22, SQL, once per process start. (evidence: backend/main.py:37-62)

**F29** — Lifespan GPU detection probes nvidia-smi/ffmpeg once; result cached in GPUInfo singleton. Runtime, C6→C14, subprocess probes, once per process start. (evidence: backend/main.py:71-76)

**F30** — Crash-safe batch commits: F15/F16/F20/F21/F22 each commit per batch so a hard kill loses at most one batch. Data, C10→C22, SQL, per batch (abstraction over the per-stage writes). (evidence: backend/api/scan.py:269-270,463,618,696,817)

**F31** — Delete-to-trash: shutil.move into per-root .duplicate_trash/, logged in deletion_logs. Data, C1→C5→C21→C3/C4→C22, HTTP+FS+SQL, on user action. (evidence: backend/api/actions.py:25-75; backend/services/file_manager.py:29-60)

**F32** — Permanent delete: os.remove, no trash copy. Data, C1→C5→C21→C3→C22, HTTP+FS+SQL, on user action. (evidence: backend/api/actions.py:43-44)

**F33** — Auto-clean bulk-deletes losing files across groups in one request. Data, C1→C5→C21+C22, HTTP+FS+SQL, on user action. (evidence: backend/api/actions.py:78-162)

**F34** — Undo restores a trashed file to its original path and flips is_undone. Data, C1→C5→C21→C4→C3→C22, HTTP+FS+SQL, on user action. (evidence: backend/api/actions.py:313-346)

**F35** — Settings GET/PUT mutate in-memory config only (not persisted to .env). Secrets-config, C1→C5, HTTP, on user action. (evidence: backend/api/actions.py:223-273)

**F36** — Thumbnails served as static files at /thumbnails/*. Runtime, C1→C5→C23, HTTP, per thumbnail render. (evidence: backend/main.py:101-105)

**F37** — Docker bind mount ./data to the SQLite DB file. Data, host↔C22, bind mount, constant while the container runs. (evidence: docker-compose.yml:8,10)

**F38** — Docker bind mount ./thumbnails to the thumbnails dir. Data, host↔C23, bind mount, constant while the container runs. (evidence: docker-compose.yml:11)

**F39** — /media:ro mount: SCAFFOLDED, commented out in docker-compose.yml. Data, C26→C3, bind mount, not wired — kept on the diagram as a marked vestige. (evidence: docker-compose.yml:12-13)

**F40** — Optional NVIDIA device passthrough (driver/runtime) into the container. Runtime, host→C25, device passthrough, constant when enabled. (evidence: docker-compose.yml:6-7,17-30; Dockerfile:11)

**F41** — CORS middleware allows dev origins :3000/:5173. Secrets-config, C1→C5, HTTP preflight, per cross-origin request in dev. (evidence: backend/main.py:88-94)

**F42** — Frontend WS auto-reconnect with 2 s backoff. Runtime, inside C1, WS, on socket loss. (evidence: frontend/src/hooks/useWebSocket.ts:63-71)

**F43** — Queue gate: on terminal status the finally block launches the oldest queued scan. Runtime, C10→C22, in-process + SQL, once per scan end. (evidence: backend/api/scan.py:960-1005)

## Glossary

| Term | Meaning |
|---|---|
| SPA | Single-Page Application; the React UI served as static files, routing handled client-side. |
| WS/WSS | WebSocket (Secure); persistent two-way channel used for live scan progress. |
| pHash | Perceptual hash; 64-bit image fingerprint compared by Hamming distance. |
| blake2b | Fast cryptographic hash; used on first+last 64 KiB of each file. |
| xxh3 | Very fast non-cryptographic hash; head/tail content key in file_cache. |
| FAISS | Facebook AI Similarity Search; binary index used to prescreen candidate pairs. |
| RMS | Root Mean Square; loudness profile used as the audio fingerprint. |
| CUVID/NVDEC/CUDA | NVIDIA video-decode and GPU-compute APIs used by ffmpeg hwaccel. |
| ORM | Object-Relational Mapper (SQLAlchemy 2.0 async) between Python and SQLite. |
| CORS | Cross-Origin Resource Sharing; lets the :3000 dev origin call :9000. |
| SPA fallback | Unknown backend routes return index.html so client routing works. |
| mtime_ns | File modification time in nanoseconds; part of the cache identity key. |
| cache_version | Per-row version gating reuse of cached pHash/audio outputs. |
| BackgroundTask | FastAPI mechanism running the scan pipeline after the HTTP response. |

## Not present (do not invent)

This system has **no** auth/OIDC layer, **no** CI/CD pipeline, **no** secrets manager, **no**
APM/external monitoring, **no** message broker, and **no** cache server. Anything resembling
those in other diagrams of this codebase is wrong. The only scaffolded (provisioned-but-unwired)
element is the `/media:ro` bind mount (C26/F39), which is commented out in `docker-compose.yml`.

### Verification (Agent 3, 2026-06-11)

**Result: PASS-with-warnings**

| Check | Result | Notes |
|---|---|---|
| XML well-formed (4 pages) | PASS | uncompressed mxfile; pages: L0 Context, Runtime (user), Scan pipeline, Ops & lifecycle |
| No edge crosses a box | PASS | 0 / 0 / 0 / 0 crossings per page (own extraction + §11 script, parent-relative coords resolved; every C# node carries `spacingLeft` so all were treated as obstacles) |
| Distinct connection points | PASS | 0 / 0 / 0 / 0 duplicates per page — also re-checked with default (0.5) exit/entry included |
| Label gaps ≥ 30 px | PASS | smallest no-waypoint labelled gap = 60 px (`p2-e-f1a` F1); all others ≥ 70 px |
| Style compliance | PASS (2 intentional exceptions) | all flow edges `rounded=1`+`strokeColor=#000000`; all C# nodes use the 3 perimeter palettes; exceptions: `p3-e-note19`/`p3-e-note23` are gray (`#999999`) arrowless note connectors mirroring the `.mmd` `-.-` note links |
| Cross-diagram consistency (F# + c# + topology) | PASS | F1–F43 each appear on ≥1 drawio page, in the master table, and in this .md; no F# > F43 anywhere; C1–C26 names/ids consistent across pages and `.mmd`; all 4 pages compared edge-by-edge against their `.mmd` (edge counts 5/22/23/17 — exact match, same directions, dashed = dotted) |
| Facts vs source (10 spot-checked) | PASS | 17 fluxes re-opened at cited file:line — F1, F2, F3 (1.5 s), F4, F8 (0.5 % throttle), F12, F20 (PHASH_VERSION=3), F22 (60 s, AUDIO_FP_VERSION=2), F26, F27–F29, F31 (shutil.move), F35 (in-memory only), F37–F40, F41 (:3000/:5173), F42 (2 s), F43 — no mismatches |
| "Not present" claims | PASS | grep `oauth\|jwt\|oidc\|sso\|sentry\|datadog\|prometheus\|redis\|kafka\|celery\|rabbitmq`: hits only in docs (README line 111 explicitly *denies* Redis) and base64 integrity hashes in `package-lock.json`; no `.github/workflows/*`, no `.gitlab-ci.yml`; `/media:ro` confirmed commented out (docker-compose.yml:12-13) |
| Mermaid sources validate | PASS | all 4 `.mmd` render via mmdc (PNGs deleted, pass/fail only) |

#### Findings

- **W1 (warning)** — the browser → C8 Duplicates-router "group review" flow is drawn on the Runtime page (`p2-e-rev`, label `group review HTTP`) and in `runtime-user.mmd`, but has **no F# id** in the master table or this document. Consistent across all artifacts, so not drift — but it is real traffic (GET `/api/duplicates*`) that escaped numbering. Suggested fix: assign it F44 in `master-flux-table.md` and propagate.
- **W2 (info)** — L0 edge `p1-e-user` (`browse & review`) and the two gray note connectors on the Scan-pipeline page intentionally break the F-prefix / black-edge rules (actor edge + note links); acceptable, listed for completeness.
- **W3 (info)** — F37's evidence `docker-compose.yml:8,10`: line 8 is the `DATABASE_URL` env var and line 10 the `./data` bind mount; both support the claim, but citing `10` alone would be tighter.
- No fixes required to the `.drawio` or `.mmd` files.

## How to regenerate

1. Update `mmd/master-flux-table.md` first — it is the single source of truth for `C#`/`F#`.
2. Re-derive each view by filtering the table (runtime / pipeline / ops categories) into its
   `.mmd` file under `mmd/`, and validate the Mermaid renders.
3. Import each `.mmd` into draw.io (Extras → Edit Diagram → format Mermaid) or edit the
   corresponding `<diagram>` page of `infrastructure-flux.drawio` directly, then re-apply the
   layout/styling/routing rules and run the verification script.
4. Method reference: `C:\Users\mtx\Desktop\md\HOWTO-flux-diagrams-mermaid-to-drawio.md`
   (§7 layout, §8 styling, §9 cookbook, §10 routing, §11 verification).
