"""Pure-Python PDF 1.4 generator for MediConnect electronic prescriptions."""

from app.modules.prescription.schemas import DoctorPrescriptionDetailResponse


def _pdf_escape(text: str) -> str:
    """Escape ASCII text for PDF literal string objects."""
    ascii_text = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, max_chars: int = 86) -> list[str]:
    """Wrap a single line of text at word boundaries for fixed-width PDF layout."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= max_chars:
            current = f"{current} {word}"
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def build_prescription_pdf(detail: DoctorPrescriptionDetailResponse) -> bytes:
    """Render a DoctorPrescriptionDetailResponse into a valid single-page PDF 1.4 document."""
    dob = detail.date_of_birth.isoformat() if detail.date_of_birth else "Not recorded"
    mrn = detail.medical_record_number or "Not recorded"
    lines: list[tuple[str, int, str]] = [
        ("F2", 15, f"{detail.hospital_name} - Electronic Prescription"),
        (
            "F1",
            10,
            f"Prescription #: {detail.prescription_number}    Status: {detail.prescription_status}",
        ),
        ("F1", 10, f"Issued At: {detail.prescribed_at.strftime('%Y-%m-%d %H:%M UTC')}"),
        ("F1", 10, "-" * 86),
        ("F2", 11, "Patient & Encounter"),
        ("F1", 10, f"Patient: {detail.patient_name}    MRN: {mrn}"),
        ("F1", 10, f"Date of Birth: {dob}    Consultation ID: #{detail.consultation_id}"),
        (
            "F1",
            10,
            f"Prescribing Clinician: {detail.doctor_name}    "
            f"Visit: {detail.slot_date.isoformat()} ({detail.appointment_mode})",
        ),
        ("F1", 10, "-" * 86),
        ("F2", 11, f"Prescribed Medications ({len(detail.items)})"),
    ]

    for idx, item in enumerate(detail.items, start=1):
        med_line = f"{idx}. {item.medication_name} - {item.dosage} ({item.frequency})"
        lines.append(("F2", 10, med_line))
        if item.duration:
            for wrapped in _wrap_text(f"   Duration: {item.duration}"):
                lines.append(("F1", 9, wrapped))
        if item.instructions:
            for wrapped in _wrap_text(f"   Instructions: {item.instructions}"):
                lines.append(("F1", 9, wrapped))

    lines.extend(
        [
            ("F1", 10, "-" * 86),
            (
                "F1",
                8,
                "Generated from authenticated MediConnect clinical record. "
                "Verify allergies and interactions clinically.",
            ),
        ]
    )

    stream_commands = ["BT"]
    y = 752
    for font, size, text in lines:
        if y < 48:
            break
        stream_commands.append(f"/{font} {size} Tf")
        stream_commands.append(f"1 0 0 1 48 {y} Tm")
        stream_commands.append(f"({_pdf_escape(text)}) Tj")
        y -= size + 6
    stream_commands.append("ET")
    content_bytes = "\n".join(stream_commands).encode("latin-1")

    objects: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(content_bytes)} >>\nstream\n".encode("latin-1")
            + content_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    output = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(output)
