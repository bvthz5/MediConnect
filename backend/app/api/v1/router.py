"""Aggregates all /api/v1 routers across the 13 MediConnect modular monolith domains."""

from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.appointment.router import router as appointment_router
from app.modules.audit.router import router as audit_router
from app.modules.consultation.router import router as consultation_router
from app.modules.doctor.router import router as doctor_router
from app.modules.documents.router import router as documents_router
from app.modules.hospital.router import router as hospital_router
from app.modules.identity.doctor_auth_router import router as doctor_auth_router
from app.modules.identity.hospital_admin_auth_router import router as hospital_admin_auth_router
from app.modules.identity.patient_auth_router import router as patient_auth_router
from app.modules.identity.router import router as identity_router
from app.modules.messaging.router import router as messaging_router
from app.modules.notification.router import router as notification_router
from app.modules.patient.router import router as patient_router
from app.modules.platform.router import router as platform_router
from app.modules.prescription.router import router as prescription_router
from app.modules.reporting.router import router as reporting_router
from app.modules.scheduling.router import router as scheduling_router
from app.modules.telehealth.router import router as telehealth_router

api_v1_router = APIRouter()

api_v1_router.include_router(health_router)
api_v1_router.include_router(doctor_auth_router)
api_v1_router.include_router(hospital_admin_auth_router)
api_v1_router.include_router(patient_auth_router)
api_v1_router.include_router(identity_router)
api_v1_router.include_router(hospital_router)
api_v1_router.include_router(doctor_router)
api_v1_router.include_router(patient_router)
api_v1_router.include_router(scheduling_router)
api_v1_router.include_router(appointment_router)
api_v1_router.include_router(consultation_router)
api_v1_router.include_router(prescription_router)
api_v1_router.include_router(telehealth_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(notification_router)
api_v1_router.include_router(messaging_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(reporting_router)
api_v1_router.include_router(platform_router)
