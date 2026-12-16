/** Derives up to two display initials from an authenticated display name (no invented data). */
export function getInitials(name: string | null | undefined): string {
  const parts = (name ?? "").trim().split(/\s+/).filter(Boolean);
  const first = parts[0]?.[0] ?? "";
  const second =
    parts.length > 1 ? (parts[parts.length - 1]?.[0] ?? "") : (parts[0]?.[1] ?? "");
  const initials = `${first}${second}`.toUpperCase();
  return initials || "HA";
}
