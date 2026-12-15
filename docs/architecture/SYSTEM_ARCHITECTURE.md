# MediConnect System Architecture

**Project:** MediConnect — Hospital Appointment Management and Telehealth Platform (`ACAD-AZR-2026-01`)
**Architecture Style:** Modular Monolith (FastAPI) + Event-Driven Background Workers (Azure Functions) + Three Independent React Portals
**Primary Cloud Platform:** Microsoft Azure PaaS

---

## 1. High-Level Topology

Only **Azure Static Web Apps** (browser assets) and **Application Gateway WAF v2** (API ingress) are publicly reachable. Every backend data service (**Azure SQL Database**, **Azure Storage**, **Azure Key Vault**, **Azure App Configuration**) has public network access disabled and is accessed strictly over **Private Endpoints** using **Managed Identities**.

```mermaid
flowchart LR
    subgraph Portals["Browser Portals (Azure Static Web Apps)"]
        PAT["Patient Portal<br/>React + TS + Vite"]
        DOC["Doctor Portal<br/>React + TS + Vite"]
        ADM["Hospital Admin Portal<br/>React + TS + Vite"]
    end

    subgraph Identity["Identity Providers (OIDC / JWT)"]
        EXT["Microsoft Entra External ID<br/>(Patients)"]
        STAFF["Microsoft Entra ID<br/>(Doctors w/ MFA, Admins)"]
    end

    subgraph VNet["Virtual Network (10.20.0.0/16)"]
        subgraph S1["snet-appgw (10.20.1.0/24)"]
            WAF["Application Gateway WAF v2<br/>OWASP 3.2"]
        end

        subgraph S2["snet-app-integration (10.20.2.0/24)"]
            API["FastAPI Modular Monolith<br/>App Service Linux (Prod + Staging Slots)"]
            FN["Azure Functions (Flex Consumption)<br/>Reminder / Cancellation / Notification / Waitlist"]
        end

        subgraph S3["snet-private-endpoints (10.20.3.0/24)"]
            SQL["Azure SQL Database<br/>TDE + Always Encrypted"]
            STG["Azure Storage<br/>Private Blobs + Queues"]
            KV["Azure Key Vault<br/>RBAC + Soft Delete"]
            AC["Azure App Configuration<br/>Feature Flags"]
        end
    end

    ACS["Azure Communication Services<br/>SMS · Email · Video Calls"]
    OBS["Application Insights + Log Analytics"]

    PAT -. OIDC .-> EXT
    DOC & ADM -. OIDC .-> STAFF
    PAT & DOC & ADM -- HTTPS 443 + Bearer JWT --> WAF
    WAF -- Gateway-only inbound --> API
    API -- Managed Identity --> SQL & STG & KV & AC
    FN -- Managed Identity --> SQL & STG & KV & AC
    API & FN --> ACS
    Portals & API & FN -. Telemetry .-> OBS
```

---

## 2. Architectural Layers & Dependency Direction

MediConnect enforces a strict unidirectional dependency flow:

| Layer | Location | Responsibility | Forbidden Dependencies |
|---|---|---|---|
| **Presentation** | `frontend/apps/*`, `frontend/packages/ui` | Accessible UI, forms, role layouts, UX route guards | Never enforces security alone; never contains secrets |
| **API / Transport** | `backend/app/api/`, `modules/*/router.py` | HTTP routing (`/api/v1/`), Pydantic v2 schemas, JWT/RBAC dependencies | Must not embed SQL queries or complex business workflows |
| **Application / Service** | `modules/*/service.py` *(Phases 2–9)* | Business rules, transactions, policy checks, audit orchestration | Must not import FastAPI `Request`/`Response` or raw Azure SDKs |
| **Domain** | `modules/*/models.py`, `app/shared/constants/` | Entities, invariants, status lifecycles, domain exceptions | Zero framework or cloud SDK imports |
| **Infrastructure / Data** | `app/database/`, `modules/*/repository.py`, `app/integrations/` | SQLAlchemy 2.x repositories, Alembic migrations, Azure Blob/Queue/ACS/Entra adapters | Business rules belong in Services, not adapters |
| **Background Processing** | `functions/*` | Timer reminders (24h/1h), cancellation queue, waiting-list offers, ACS delivery retries | Never placed inside synchronous booking HTTP requests |

---

## 3. Core Runtime Flows

### 3.1 Atomic Appointment Booking (Double-Booking Prevention)
1. Patient discovers active doctors and views indicative `Available` slots.
2. Booking submits a single transactional API request.
3. Within one short SQLAlchemy transaction against Azure SQL:
   - Conditionally update `AppointmentSlot` from `Available` to `Reserved` checking `SlotStatus = 'Available'` and `RowVersion`.
   - If zero rows are updated, roll back and return `409 Conflict` (`ConflictError`).
   - Insert `Appointment` (`Booked`) guarded additionally by filtered unique index `UX_Appointment_ActiveSlot`.
   - Insert `Notification` rows for confirmation, 24h reminder, and 1h reminder.
   - Commit transaction. UI confirms booking **only** after HTTP commit succeeds.

### 3.2 Asynchronous Background Processing
- **24h / 1h Reminders:** `functions/reminder_worker` runs on a timer trigger, finds due `Notification` rows where patient consent permits SMS/Email, and enqueues idempotent dispatch jobs.
- **Cancellations & Waiting List:** Cancellation commits appointment status `Cancelled` + releases `AppointmentSlot` to `Available`, then publishes a `CancellationEventMessage` to Azure Queue Storage (`appointment-cancellations`). `cancellation_worker` and `waiting_list_worker` process eligible waiting-list entries asynchronously.
- **Idempotency:** Every queue payload includes a deterministic SHA-256 `idempotency_key`; retries never send duplicate SMS or email messages.

---

## 4. Scope Boundaries

Explicitly **out of scope** for Release 1 unless approved via formal change control:
- Pharmacy dispensing and inventory management
- Laboratory and diagnostic imaging management
- Inpatient admission, bed, and ward management
- Billing, payment collection, and insurance claims
- Emergency / triage workflows
- HL7 FHIR external integrations
- Multi-hospital tenancy (`DEC-01`)
- Receptionist portal / role (`DEC-05`, marked TBC)
