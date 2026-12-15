# MediConnect REST API Standards

## 1. Versioning & Base Paths

- **Business REST APIs:** `/api/v1/<resource>` (e.g., `/api/v1/identity/me`, `/api/v1/appointments`).
- **Infrastructure Probes (unversioned root):**
  - `GET /health/live` — Fast process liveness probe (zero database calls; returns `200 OK`).
  - `GET /health/ready` — Readiness probe executing non-destructive SQL `SELECT 1` (returns `200 OK` when healthy or `503 Service Unavailable` when degraded; used by App Service slot swap verification).
- **OpenAPI Documentation:**
  - OpenAPI JSON: `/api/v1/openapi.json`
  - Swagger UI: `/docs`
  - ReDoc: `/redoc`

---

## 2. Consistent Response Envelopes

### Single Resource (`ApiResponse[T]`)
```json
{
  "data": {},
  "correlation_id": "7c0b5d2e-1a11-4c3d-9e51-000000000001"
}
```

### Paginated Collection (`PaginatedResponse[T]`)
Query parameters enforced via `get_pagination_params` and `get_sort_params`:
- `page`: 1-based integer (`>= 1`, default `1`)
- `page_size`: integer (`1..100`, default `20`)
- `sort_by`: allow-listed field name per endpoint
- `sort_order`: `asc` | `desc` (default `asc`)

```json
{
  "items": [],
  "meta": {
    "page": 1,
    "page_size": 20,
    "total_items": 42,
    "total_pages": 3,
    "has_next": true,
    "has_previous": false
  }
}
```

### Standardized Error Envelope (`ErrorEnvelope`)
All domain exceptions (`MediConnectError`), Pydantic request validation errors (`422`), and unhandled exceptions (`500`) return the same structure via `backend/app/core/exceptions.py`:

```json
{
  "error": "conflict",
  "message": "The selected appointment slot is no longer available.",
  "status_code": 409,
  "correlation_id": "7c0b5d2e-1a11-4c3d-9e51-000000000001",
  "details": [
    {
      "field": "slot_id",
      "message": "Slot already reserved.",
      "code": "slot_conflict"
    }
  ]
}
```

---

## 3. HTTP Status Code Conventions

| Status | Meaning in MediConnect |
|---|---|
| `200 OK` | Successful read, update, or action |
| `201 Created` | Resource created (returns canonical server-committed state) |
| `204 No Content` | Successful action with no response body |
| `401 Unauthorized` | Missing, expired, malformed, or untrusted Entra JWT (`WWW-Authenticate: Bearer`) |
| `403 Forbidden` | Authenticated caller lacks required role, Doctor MFA (`amr`), or care-relationship entitlement |
| `404 Not Found` | Resource does not exist (or hidden when caller is not entitled) |
| `409 Conflict` | Duplicate unique code/registration number, or slot booking `RowVersion`/status conflict |
| `422 Unprocessable Entity` | Request schema or domain validation failure |
| `503 Service Unavailable` | Downstream Azure SQL or required dependency unavailable (`/health/ready`) |

---

## 4. Headers, Dates & Tracing

- **Correlation ID:** Every request accepts or generates `X-Correlation-ID` (UUID) via `CorrelationIdMiddleware`, binds it to structured logs, returns it in response headers, and passes it into `AuditEvent.CorrelationID`.
- **Timestamps:** All API timestamps are ISO-8601 UTC (`2026-12-15T09:30:00Z`). Portals convert to the configured hospital time zone (`HospitalConfiguration.HospitalTimeZone`) for display.
- **Security Headers:** `SecurityHeadersMiddleware` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store`.
