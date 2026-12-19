"""SQLAlchemy 2.x ORM model for the medical documents module (Wave 10).

Owns: MedicalDocument (1 table, 10 columns).
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, Integer, desc, text
from sqlalchemy.dialects.mssql import BIT, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.consultation.models import Consultation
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
