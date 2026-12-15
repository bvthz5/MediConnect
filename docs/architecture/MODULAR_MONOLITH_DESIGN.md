# MediConnect Modular Monolith Design

## 1. Why Modular Monolith (Not Microservices)

MediConnect uses a **single FastAPI deployment** backed by a **single Microsoft Azure SQL Database** organized into **13 strictly bounded vertical modules**.

Key engineering reasons:
1. **Transactional integrity across domains:** Atomic appointment booking updates `AppointmentSlot` (`scheduling`), inserts `Appointment` (`appointment`), and creates `Notification` records (`notification`) in one short ACID transaction without distributed-saga complexity.
2. **Strong relational consistency:** Database Design v2.0 defines 27 3NF tables with 37 foreign-key relationships (`NO ACTION`, no cascade deletes) and filtered unique indexes (`UX_Appointment_ActiveSlot`).
3. **Operational simplicity for blue-green releases:** One App Service deployment (Production + Staging slot) and one Alembic migration chain enable zero-downtime swaps and deterministic automatic swap-back.
4. **Clear team/phase modularity:** Each module owns its vertical slice and exposes explicit service interfaces, preventing spaghetti cross-table queries while preserving the option to extract high-scale workloads later if ever justified.

---

## 2. The 13 Domain Modules

| # | Module (`backend/app/modules/`) | API Prefix (`/api/v1/...`) | Owned Tables (DB Design v2.0) | Delivery Phase |
|---|---|---|---|---|
| 1 | `identity` | `/identity` | `UserAccount`, `Role`, `UserRole` | Phase 1 (`/me`) & Phase 3 |
| 2 | `hospital` | `/hospital` | `Department`, `Specialization`, `HospitalConfiguration` | Phase 4 |
| 3 | `doctor` | `/doctors` | `Doctor`, `DoctorDepartment`, `DoctorSpecialization` | Phases 4–5 |
| 4 | `patient` | `/patients` | `Patient`, `PatientConsent` | Phase 6 |
| 5 | `scheduling` | `/scheduling` | `DoctorWorkingHour`, `DoctorLeave`, `HospitalHoliday`, `AppointmentSlot` | Phases 4–5 |
| 6 | `appointment` | `/appointments` | `Appointment`, `WaitingListEntry` | Phase 7 |
| 7 | `consultation` | `/consultations` | `Consultation`, `ConsultationNote` | Phase 8 |
| 8 | `prescription` | `/prescriptions` | `Prescription`, `PrescriptionItem` | Phase 8 |
| 9 | `telehealth` | `/telehealth` | `TelehealthSession` | Phase 9 |
| 10 | `documents` | `/documents` | `MedicalDocument` | Phase 8 |
| 11 | `notification` | `/notifications` | `Notification`, `NotificationDelivery` | Phase 9 |
| 12 | `audit` | `/audit` | `PatientRecordAccessLog`, `AuditEvent` | Phases 3, 4 & 8 |
| 13 | `reporting` | `/reporting` | *(None — read-only aggregation)* | Phase 4+ |

---

## 3. Target Internal Structure per Module

As each module is implemented in Phases 2–9, it follows a uniform internal layout (files are added only when needed — never as empty stubs):

```text
backend/app/modules/<module_name>/
├── __init__.py       # MODULE_NAME, OWNED_TABLES, public service interface exports
├── router.py         # FastAPI APIRouter (HTTP transport, Pydantic validation, RBAC deps)
├── schemas.py        # Pydantic v2 request/response DTOs
├── models.py         # SQLAlchemy 2.x ORM models for owned tables ONLY
├── repository.py     # Data-access queries scoped to owned tables
├── service.py        # Business rules, policy checks, transaction coordination
├── dependencies.py   # Module-specific FastAPI dependency wiring
└── tests/            # Module unit, service, and API tests
```

---

## 4. Module Boundary Rules

1. **Single Table Ownership:** Only the owning module may write (`INSERT`/`UPDATE`) to its owned tables. Other modules must call the owning module's public `service` interface.
2. **No Cross-Module Repository Imports:** Module A must never import `modules.b.repository`.
3. **Read-Only Reporting Exception:** The `reporting` module owns no tables and executes explicit read-only aggregate queries (no writes).
4. **Cross-Cutting Audit:** Every read or write of a patient record emits an entry through the `audit` module interface (`PatientRecordAccessLog` / `AuditEvent`).
5. **Cloud SDK Isolation:** Business services depend on `Protocol` ports defined in `backend/app/integrations/` (`BlobStoragePort`, `QueuePublisherPort`, `CommunicationServicesPort`) so unit tests run cleanly without live Azure credentials.
