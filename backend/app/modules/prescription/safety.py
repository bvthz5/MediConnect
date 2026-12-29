"""Backend medication safety screening service & clinical knowledge provider contract."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Protocol

from sqlalchemy import select, true
from sqlalchemy.orm import Session

from app.modules.patient.models import PatientAllergy, PatientAllergyAssessment
from app.modules.prescription.models import Prescription, PrescriptionItem
from app.modules.prescription.schemas import (
    PrescriptionItemInput,
    PrescriptionSafetyScreenResponse,
    PrescriptionSafetyWarning,
)


@dataclass(frozen=True)
class KnowledgeBaseWarning:
    """Structured warning returned by a configured clinical medication knowledge provider."""

    warning_category: Literal[
        "DrugInteraction",
        "AllergyCrossReactivity",
        "Contraindication",
    ]
    severity: Literal["Mild", "Moderate", "Major", "Severe", "LifeThreatening", "Contraindicated"]
    affected_medications: tuple[str, ...]
    explanation: str
    requires_acknowledgement: bool = False


class MedicationKnowledgeProviderProtocol(Protocol):
    """Port for a licensed clinical drug knowledge base (e.g., DrugBank, FDB)."""

    @property
    def is_configured(self) -> bool: ...

    @property
    def source_name(self) -> str | None: ...

    @property
    def source_version(self) -> str | None: ...

    def normalize_ingredients(self, medication_name: str) -> list[str]: ...

    def check_interactions(
        self, ingredients_by_med: dict[str, list[str]]
    ) -> list[KnowledgeBaseWarning]: ...

    def check_allergy_cross_reactivity(
        self,
        ingredients_by_med: dict[str, list[str]],
        allergies: list[PatientAllergy],
    ) -> list[KnowledgeBaseWarning]: ...

    def check_contraindications(
        self, ingredients_by_med: dict[str, list[str]]
    ) -> list[KnowledgeBaseWarning]: ...


class UnconfiguredMedicationKnowledgeProvider:
    """Fail-honest default provider when no licensed drug knowledge base is configured."""

    is_configured: bool = False
    source_name: str | None = None
    source_version: str | None = None

    def normalize_ingredients(self, medication_name: str) -> list[str]:
        return []

    def check_interactions(
        self, ingredients_by_med: dict[str, list[str]]
    ) -> list[KnowledgeBaseWarning]:
        return []

    def check_allergy_cross_reactivity(
        self,
        ingredients_by_med: dict[str, list[str]],
        allergies: list[PatientAllergy],
    ) -> list[KnowledgeBaseWarning]:
        return []

    def check_contraindications(
        self, ingredients_by_med: dict[str, list[str]]
    ) -> list[KnowledgeBaseWarning]:
        return []


_ACTIVE_PROVIDER: MedicationKnowledgeProviderProtocol = UnconfiguredMedicationKnowledgeProvider()


def get_medication_knowledge_provider() -> MedicationKnowledgeProviderProtocol:
    """Return the active clinical medication knowledge provider."""
    return _ACTIVE_PROVIDER


def _tokens(raw: str) -> set[str]:
    cleaned = "".join(ch.lower() if ch.isalnum() else " " for ch in raw)
    return {tok for tok in cleaned.split() if len(tok) >= 3}


class PrescriptionSafetyService:
    """Screens drafted medications against patient allergies, active Rx, and knowledge base."""

    def __init__(
        self,
        *,
        db: Session,
        provider: MedicationKnowledgeProviderProtocol | None = None,
    ) -> None:
        self._db = db
        self._provider = provider or get_medication_knowledge_provider()

    def screen(
        self,
        *,
        hospital_id: int,
        patient_id: int,
        items: list[PrescriptionItemInput],
        exclude_prescription_id: int | None = None,
    ) -> PrescriptionSafetyScreenResponse:
        """Run structured safety screening and return warnings + completeness metadata."""
        now_utc = datetime.now(UTC)
        warnings: list[PrescriptionSafetyWarning] = []

        assessment = self._db.execute(
            select(PatientAllergyAssessment).where(
                PatientAllergyAssessment.hospital_id == hospital_id,
                PatientAllergyAssessment.patient_id == patient_id,
            )
        ).scalar_one_or_none()
        allergy_status = assessment.allergy_status if assessment else "NotAssessed"

        if allergy_status in ("NotAssessed", "Unknown"):
            warnings.append(
                PrescriptionSafetyWarning(
                    warning_category="AllergyStatus",
                    severity="Moderate",
                    affected_medications=[],
                    explanation=(
                        f"Patient allergy status is '{allergy_status}'. Missing allergy assessment "
                        "must not be treated as No Known Allergies."
                    ),
                    clinical_source="MediConnect Patient Allergy Assessment",
                    requires_acknowledgement=False,
                )
            )

        active_allergies = (
            self._db.execute(
                select(PatientAllergy).where(
                    PatientAllergy.hospital_id == hospital_id,
                    PatientAllergy.patient_id == patient_id,
                    PatientAllergy.is_active == true(),
                    PatientAllergy.verification_status != "Refuted",
                )
            )
            .scalars()
            .all()
        )

        # 1. Direct allergen matching against recorded PatientAllergy records
        for item in items:
            med_name = item.medication_name.strip()
            med_lower = med_name.lower()
            med_tokens = _tokens(med_name)
            for allergy in active_allergies:
                allergen_lower = allergy.allergen_name.strip().lower()
                allergen_tokens = _tokens(allergy.allergen_name)
                if (
                    allergen_lower in med_lower
                    or med_lower in allergen_lower
                    or bool(med_tokens & allergen_tokens)
                ):
                    is_severe = allergy.severity in ("Severe", "LifeThreatening")
                    warnings.append(
                        PrescriptionSafetyWarning(
                            warning_category="Allergy",
                            severity=allergy.severity,  # type: ignore[arg-type]
                            affected_medications=[med_name],
                            explanation=(
                                f"Patient has recorded {allergy.severity} allergy to "
                                f"'{allergy.allergen_name}'"
                                + (f" (Reaction: {allergy.reaction})." if allergy.reaction else ".")
                            ),
                            clinical_source="MediConnect Patient Allergy Record",
                            requires_acknowledgement=is_severe,
                        )
                    )

        # 2. Duplicate medication checks (in-draft + active Issued prescriptions)
        seen_in_draft: dict[str, str] = {}
        for item in items:
            med_name = item.medication_name.strip()
            key = med_name.lower()
            if key in seen_in_draft:
                warnings.append(
                    PrescriptionSafetyWarning(
                        warning_category="DuplicateTherapy",
                        severity="Moderate",
                        affected_medications=[med_name],
                        explanation=(
                            f"Duplicate medication '{med_name}' appears multiple times "
                            "in this prescription."
                        ),
                        clinical_source="MediConnect Prescription Draft Validation",
                        requires_acknowledgement=False,
                    )
                )
            else:
                seen_in_draft[key] = med_name

        active_rx_stmt = (
            select(Prescription, PrescriptionItem)
            .join(
                PrescriptionItem,
                PrescriptionItem.prescription_id == Prescription.prescription_id,
            )
            .where(
                Prescription.hospital_id == hospital_id,
                Prescription.patient_id == patient_id,
                Prescription.prescription_status == "Issued",
            )
        )
        if exclude_prescription_id is not None:
            active_rx_stmt = active_rx_stmt.where(
                Prescription.prescription_id != exclude_prescription_id
            )
        active_rx_rows = self._db.execute(active_rx_stmt).all()

        active_meds_by_lower: dict[str, list[str]] = defaultdict(list)
        for rx, rx_item in active_rx_rows:
            active_meds_by_lower[rx_item.medication_name.strip().lower()].append(
                rx.prescription_number
            )

        for key, med_name in seen_in_draft.items():
            if key in active_meds_by_lower:
                rx_nums = ", ".join(sorted(set(active_meds_by_lower[key])))
                warnings.append(
                    PrescriptionSafetyWarning(
                        warning_category="DuplicateTherapy",
                        severity="Moderate",
                        affected_medications=[med_name],
                        explanation=(
                            f"'{med_name}' is already present on active Issued prescription(s): "
                            f"{rx_nums}."
                        ),
                        clinical_source="MediConnect Active Prescription History",
                        requires_acknowledgement=False,
                    )
                )

        # 3. Configured clinical knowledge base screening (ingredients, DDI, cross-allergy, CI)
        if self._provider.is_configured:
            ingredients_by_med: dict[str, list[str]] = {}
            all_med_names = [item.medication_name.strip() for item in items] + [
                rx_item.medication_name.strip() for _rx, rx_item in active_rx_rows
            ]
            for name in dict.fromkeys(all_med_names):
                ingredients_by_med[name] = self._provider.normalize_ingredients(name)

            # Duplicate active ingredient detection across drafted & active meds
            meds_per_ingredient: dict[str, list[str]] = defaultdict(list)
            draft_names_set = {item.medication_name.strip() for item in items}
            for med_name, ing_list in ingredients_by_med.items():
                for ing in ing_list:
                    meds_per_ingredient[ing.lower()].append(med_name)

            for ing_lower, meds in meds_per_ingredient.items():
                unique_meds = list(dict.fromkeys(meds))
                if len(unique_meds) >= 2 and any(m in draft_names_set for m in unique_meds):
                    warnings.append(
                        PrescriptionSafetyWarning(
                            warning_category="DuplicateIngredient",
                            severity="Major",
                            affected_medications=unique_meds,
                            explanation=(
                                f"Duplicate active ingredient '{ing_lower}' detected across: "
                                f"{', '.join(unique_meds)}."
                            ),
                            clinical_source=self._provider.source_name or "Clinical Knowledge Base",
                            requires_acknowledgement=True,
                        )
                    )

            for kb_warn in (
                self._provider.check_interactions(ingredients_by_med)
                + self._provider.check_allergy_cross_reactivity(
                    ingredients_by_med, list(active_allergies)
                )
                + self._provider.check_contraindications(ingredients_by_med)
            ):
                warnings.append(
                    PrescriptionSafetyWarning(
                        warning_category=kb_warn.warning_category,
                        severity=kb_warn.severity,
                        affected_medications=list(kb_warn.affected_medications),
                        explanation=kb_warn.explanation,
                        clinical_source=self._provider.source_name or "Clinical Knowledge Base",
                        requires_acknowledgement=kb_warn.requires_acknowledgement
                        or kb_warn.severity
                        in ("Major", "Severe", "LifeThreatening", "Contraindicated"),
                    )
                )

            return PrescriptionSafetyScreenResponse(
                screening_complete=True,
                knowledge_base_status="CONFIGURED",
                knowledge_base_source=self._provider.source_name,
                knowledge_base_version=self._provider.source_version,
                screened_at=now_utc,
                allergy_status=allergy_status,  # type: ignore[arg-type]
                screening_notice=None,
                warnings=warnings,
            )

        return PrescriptionSafetyScreenResponse(
            screening_complete=False,
            knowledge_base_status="UNCONFIGURED",
            knowledge_base_source=None,
            knowledge_base_version=None,
            screened_at=now_utc,
            allergy_status=allergy_status,  # type: ignore[arg-type]
            screening_notice=(
                "No validated clinical drug knowledge base (e.g., DrugBank or FDB) is configured. "
                "Drug-drug interaction, cross-allergy, and contraindication screening could not be "
                "completed."
            ),
            warnings=warnings,
        )
