"""SQLAlchemy 2.x ORM models for the medical documents & investigations module (Wave 10).

Owns: MedicalDocument, InvestigationRequest.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    desc,
    text,
)
from sqlalchemy.dialects.mssql import BIT, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.consultation.models import Consultation
    from app.modules.doctor.models import Doctor
    from app.modules.identity.models import UserAccount
    from app.modules.patient.models import Patient


class MedicalDocument(Base):
    """Metadata of a patient medical document stored in private Azure Blob Storage."""

    __tablename__ = "MedicalDocument"
    __table_args__ = (Index("IX_MedicalDocument_Patient", "PatientID", desc("UploadedAt")),)

    medical_document_id: Mapped[int] = mapped_column(
        "MedicalDocumentID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    consultation_id: Mapped[int | None] = mapped_column(
        "ConsultationID",
        BigInteger,
        ForeignKey("Consultation.ConsultationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    uploaded_by_user_id: Mapped[int] = mapped_column(
        "UploadedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column("DocumentType", NVARCHAR(50), nullable=False)
    original_file_name: Mapped[str] = mapped_column(
        "OriginalFileName", NVARCHAR(255), nullable=False
    )
    blob_object_key: Mapped[str] = mapped_column("BlobObjectKey", NVARCHAR(512), nullable=False)
    content_type: Mapped[str] = mapped_column("ContentType", NVARCHAR(100), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        "UploadedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    is_released: Mapped[bool] = mapped_column(
        "IsReleased", BIT, nullable=False, server_default=text("0")
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    patient: Mapped["Patient"] = relationship(
        "Patient", back_populates="medical_documents", passive_deletes=True
    )
    consultation: Mapped["Consultation | None"] = relationship(
        "Consultation", back_populates="medical_documents", passive_deletes=True
    )
    uploaded_by_user: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="uploaded_documents", passive_deletes=True
    )


class InvestigationRequest(Base):
    """Doctor-ordered laboratory or imaging investigation request and clinical interpretation."""

    __tablename__ = "InvestigationRequest"
    __table_args__ = (
        CheckConstraint(
            "InvestigationCategory IN (N'Lab', N'Imaging')",
            name="CK_InvestigationRequest_Category",
        ),
        CheckConstraint(
            "Priority IN (N'Routine', N'Urgent', N'Stat')",
            name="CK_InvestigationRequest_Priority",
        ),
        CheckConstraint(
            "InvestigationStatus IN (N'Requested', N'InProgress', N'Completed', N'Cancelled')",
            name="CK_InvestigationRequest_Status",
        ),
        Index(
            "IX_InvestigationRequest_Hospital_Doctor",
            "HospitalID",
            "DoctorID",
            desc("RequestedAt"),
        ),
        Index("IX_InvestigationRequest_Patient", "PatientID", desc("RequestedAt")),
    )

    investigation_request_id: Mapped[int] = mapped_column(
        "InvestigationRequestID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    consultation_id: Mapped[int | None] = mapped_column(
        "ConsultationID",
        BigInteger,
        ForeignKey("Consultation.ConsultationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    medical_document_id: Mapped[int | None] = mapped_column(
        "MedicalDocumentID",
        BigInteger,
        ForeignKey("MedicalDocument.MedicalDocumentID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    investigation_category: Mapped[str] = mapped_column(
        "InvestigationCategory", NVARCHAR(20), nullable=False
    )
    test_name: Mapped[str] = mapped_column("TestName", NVARCHAR(160), nullable=False)
    clinical_indication: Mapped[str | None] = mapped_column(
        "ClinicalIndication", NVARCHAR(1000), nullable=True
    )
    priority: Mapped[str] = mapped_column(
        "Priority", NVARCHAR(20), nullable=False, server_default=text("N'Routine'")
    )
    investigation_status: Mapped[str] = mapped_column(
        "InvestigationStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Requested'"),
    )
    findings_summary: Mapped[str | None] = mapped_column(
        "FindingsSummary", NVARCHAR(2000), nullable=True
    )
    clinical_interpretation: Mapped[str | None] = mapped_column(
        "ClinicalInterpretation", NVARCHAR(2000), nullable=True
    )
    requested_at: Mapped[datetime] = mapped_column(
        "RequestedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        "CompletedAt", DATETIME2(precision=3), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    patient: Mapped["Patient"] = relationship("Patient", passive_deletes=True)
    doctor: Mapped["Doctor"] = relationship("Doctor", passive_deletes=True)
    consultation: Mapped["Consultation | None"] = relationship("Consultation", passive_deletes=True)
    medical_document: Mapped["MedicalDocument | None"] = relationship(
        "MedicalDocument", passive_deletes=True
    )


class DoctorCredentialDocument(Base):
    """Protected qualification and medical registration document uploaded by a doctor."""

    __tablename__ = "DoctorCredentialDocument"
    __table_args__ = (
        CheckConstraint(
            "DocumentCategory IN (N'Qualification', N'MedicalRegistration', "
            "N'BoardCertificate', N'Other')",
            name="CK_DoctorCredentialDocument_Category",
        ),
        CheckConstraint(
            "VerificationStatus IN (N'Pending', N'Verified', N'Rejected')",
            name="CK_DoctorCredentialDocument_Status",
        ),
        Index(
            "IX_DoctorCredentialDocument_Doctor_Hospital",
            "DoctorID",
            "HospitalID",
            desc("UploadedAt"),
        ),
    )

    credential_document_id: Mapped[int] = mapped_column(
        "CredentialDocumentID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    document_category: Mapped[str] = mapped_column(
        "DocumentCategory", NVARCHAR(40), nullable=False
    )
    title: Mapped[str] = mapped_column("Title", NVARCHAR(160), nullable=False)
    original_file_name: Mapped[str] = mapped_column(
        "OriginalFileName", NVARCHAR(260), nullable=False
    )
    blob_object_key: Mapped[str] = mapped_column("BlobObjectKey", NVARCHAR(512), nullable=False)
    content_type: Mapped[str] = mapped_column("ContentType", NVARCHAR(100), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        "VerificationStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Pending'"),
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        "UploadedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        "ReviewedAt", DATETIME2(precision=3), nullable=True
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        "ReviewedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    reviewer_notes: Mapped[str | None] = mapped_column(
        "ReviewerNotes", NVARCHAR(500), nullable=True
    )

    doctor: Mapped["Doctor"] = relationship("Doctor", passive_deletes=True)
