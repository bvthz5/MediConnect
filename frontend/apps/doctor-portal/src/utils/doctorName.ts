/**
 * Normalizes a doctor display name so a leading "Dr." title appears only once
 * (e.g. "Dr. Dr. Emerin John" -> "Dr. Emerin John") while preserving email
 * identifiers and generic "Doctor" fallbacks verbatim.
 */
export function formatDoctorDisplayName(name: string | null | undefined): string | null {
  const cleaned = name?.trim().replace(/\s+/g, " ") ?? "";
  if (!cleaned) {
    return null;
  }
  if (cleaned.includes("@") || cleaned.toLowerCase() === "doctor") {
    return cleaned;
  }

  const withoutTitle = cleaned.replace(/^(?:dr\.\s*|dr\s+)+/i, "").trim();
  if (!withoutTitle) {
    return "Doctor";
  }
  return `Dr. ${withoutTitle}`;
}

/**
 * Resolves the first non-empty candidate name using normalized "Dr." formatting,
 * falling back to "Doctor".
 */
export function resolveDoctorDisplayName(
  ...candidates: Array<string | null | undefined>
): string {
  for (const candidate of candidates) {
    const formatted = formatDoctorDisplayName(candidate);
    if (formatted) {
      return formatted;
    }
  }
  return "Doctor";
}
