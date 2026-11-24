# API documentation

The backend runs independently at `http://127.0.0.1:8001`. Interactive documentation is available at `/docs`.

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/health` | Service availability |
| GET | `/api/projects` | List development-only in-memory projects |
| POST | `/api/projects` | Create a project |
| POST | `/api/projects/{project_id}/uploads/design` | Receive a design multipart upload without persistence |
| POST | `/api/projects/{project_id}/uploads/as-built` | Receive an as-built multipart upload without persistence |
| POST | `/api/projects/{project_id}/analysis` | Return `501 Not Implemented` |
| GET | `/api/projects/{project_id}/analysis` | Return `501` until real results exist |

The frontend uses `VITE_API_BASE_URL`, defaulting to `http://127.0.0.1:8001`.
