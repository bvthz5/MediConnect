"""Service layer for Doctor Medical Investigations & Documents."""

from __future__ import annotations

from app.modules.documents.repository import DocumentRow, InvestigationRow, SqlDocumentsRepository
from app.modules.documents.schemas import (
    InvestigationRequestCreateRequest,
    InvestigationRequestItem,
    InvestigationRequestListResponse,
    InvestigationRequestUpdateRequest,
    MedicalDocumentItem,
    PatientInvestigationHistoryResponse,
)
from app.modules.documents.storage import DocumentStorageService, validate_medical_upload
from app.modules.hospital.context import HospitalContext


def _to_doc_item(doc: DocumentRow) -> MedicalDocumentItem:
    return MedicalDocumentItem(
        medical_document_id=doc.medical_document_id,
        hospital_id=doc.hospital_id,
        patient_id=doc.patient_id,
        consultation_id=doc.consultation_id,
        uploaded_by_user_id=doc.uploaded_by_user_id,
        document_type=doc.document_type,
        original_file_name=doc.original_file_name,
        content_type=doc.content_type,
        uploaded_at=doc.uploaded_at,
        is_released=doc.is_released,
    )


def _to_investigation_item(row: InvestigationRow) -> InvestigationRequestItem:
    return InvestigationRequestItem(
        investigation_request_id=row.investigation_request_id,
        hospital_id=row.hospital_id,
        patient_id=row.patient_id,
        patient_name=row.patient_name,
        medical_record_number=row.medical_record_number,
        doctor_id=row.doctor_id,
        consultation_id=row.consultation_id,
        medical_document_id=row.medical_document_id,
        document=_to_doc_item(row.document) if row.document else None,
        investigation_category=row.investigation_category,  # type: ignore[arg-type]
        test_name=row.test_name,
        clinical_indication=row.clinical_indication,
        priority=row.priority,  # type: ignore[arg-type]
        investigation_status=row.investigation_status,  # type: ignore[arg-type]
        findings_summary=row.findings_summary,
        clinical_interpretation=row.clinical_interpretation,
        requested_at=row.requested_at,
        completed_at=row.completed_at,
        updated_at=row.updated_at,
    )


class DocumentsService:
    """Coordinates doctor investigation orders, reports, and clinical links."""

    def __init__(
        self,
        repository: SqlDocumentsRepository,
        storage: DocumentStorageService | None = None,
    ) -> None:
        self._repository = repository
        self._storage = storage or DocumentStorageService()

    def list_investigations(
        self,
        *,
        context: HospitalContext,
        patient_id: int | None = None,
        status_filter: str | None = None,
        category_filter: str | None = None,
        consultation_id: int | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> InvestigationRequestListResponse:
        rows, total = self._repository.list_investigations(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            patient_id=patient_id,
            status_filter=status_filter,
            category_filter=category_filter,
            consultation_id=consultation_id,
            search=search,
            page=page,
            page_size=page_size,
        )
        return InvestigationRequestListResponse(
            items=[_to_investigation_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def create_investigation(
        self,
        *,
        context: HospitalContext,
        payload: InvestigationRequestCreateRequest,
        correlation_id: str | None,
    ) -> InvestigationRequestItem:
        row = self._repository.create_investigation(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            patient_id=payload.patient_id,
            consultation_id=payload.consultation_id,
            investigation_category=payload.investigation_category,
            test_name=payload.test_name,
            clinical_indication=payload.clinical_indication,
            priority=payload.priority,
            correlation_id=correlation_id,
        )
        return _to_investigation_item(row)

    def get_investigation_detail(
        self,
        *,
        context: HospitalContext,
        investigation_id: int,
        source_ip: str,
    ) -> InvestigationRequestItem:
        row = self._repository.get_investigation_detail(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            investigation_id=investigation_id,
            source_ip=source_ip,
        )
        return _to_investigation_item(row)

    def update_investigation(
        self,
        *,
        context: HospitalContext,
        investigation_id: int,
        payload: InvestigationRequestUpdateRequest,
        correlation_id: str | None,
    ) -> InvestigationRequestItem:
        row = self._repository.update_investigation(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            investigation_id=investigation_id,
            investigation_status=payload.investigation_status,
            findings_summary=payload.findings_summary,
            clinical_interpretation=payload.clinical_interpretation,
            consultation_id=payload.consultation_id,
            medical_document_id=payload.medical_document_id,
            correlation_id=correlation_id,
        )
        return _to_investigation_item(row)

    def list_patient_history(
        self,
        *,
        context: HospitalContext,
        patient_id: int,
        source_ip: str,
    ) -> PatientInvestigationHistoryResponse:
        patient_name, mrn, reqs, docs = self._repository.list_patient_history(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            patient_id=patient_id,
            source_ip=source_ip,
        )
        return PatientInvestigationHistoryResponse(
            patient_id=patient_id,
            patient_name=patient_name,
            medical_record_number=mrn,
            investigations=[_to_investigation_item(r) for r in reqs],
            documents=[_to_doc_item(d) for d in docs],
        )

    def upload_medical_report(
        self,
        *,
        context: HospitalContext,
        patient_id: int,
        document_type: str,
        consultation_id: int | None,
        investigation_id: int | None,
        filename: str | None,
        content_type: str | None,
        data: bytes,
        correlation_id: str | None,
    ) -> MedicalDocumentItem:
        validated = validate_medical_upload(
            filename=filename,
            content_type=content_type,
            data=data,
        )
        # Verify entitlement before writing blob bytes
        self._repository.list_patient_history(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            patient_id=patient_id,
            source_ip="upload-check",
        )
        blob_key = self._storage.save_document(
            hospital_id=context.hospital_id,
            patient_id=patient_id,
            upload=validated,
        )
        doc = self._repository.create_medical_document(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            patient_id=patient_id,
            consultation_id=consultation_id,
            investigation_id=investigation_id,
            document_type=document_type,
            original_file_name=validated.safe_filename,
            blob_object_key=blob_key,
            content_type=validated.content_type,
            correlation_id=correlation_id,
        )
        return _to_doc_item(doc)

    def download_medical_report(
        self,
        *,
        context: HospitalContext,
        document_id: int,
        source_ip: str,
    ) -> tuple[MedicalDocumentItem, bytes]:
        doc = self._repository.get_authorized_document(
            hospital_id=context.hospital_id,
            user_id=context.user_id,
            document_id=document_id,
            source_ip=source_ip,
        )
        raw = self._storage.load_document(blob_object_key=doc.blob_object_key)
        return _to_doc_item(doc), raw
