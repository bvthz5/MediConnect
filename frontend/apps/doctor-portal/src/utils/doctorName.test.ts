import { describe, expect, it } from "vitest";
import { formatDoctorDisplayName, resolveDoctorDisplayName } from "./doctorName";

describe("doctorName utilities", () => {
  it("collapses duplicate Dr. prefixes into a single prefix", () => {
    expect(formatDoctorDisplayName("Dr. Dr. Emerin John")).toBe("Dr. Emerin John");
    expect(formatDoctorDisplayName("Dr.Dr. Emerin John")).toBe("Dr. Emerin John");
    expect(formatDoctorDisplayName("dr. dr Emerin John")).toBe("Dr. Emerin John");
    expect(formatDoctorDisplayName("Dr.   Dr.   Emerin John")).toBe("Dr. Emerin John");
  });

  it("adds Dr. once when missing without mangling Dr-prefixed given names", () => {
    expect(formatDoctorDisplayName("Emerin John")).toBe("Dr. Emerin John");
    expect(formatDoctorDisplayName("Dr. Emerin John")).toBe("Dr. Emerin John");
    expect(formatDoctorDisplayName("Drew Smith")).toBe("Dr. Drew Smith");
  });

  it("preserves email fallbacks and empty/title-only values safely", () => {
    expect(formatDoctorDisplayName("emerin@trinity.org")).toBe("emerin@trinity.org");
    expect(formatDoctorDisplayName("Doctor")).toBe("Doctor");
    expect(formatDoctorDisplayName("Dr.")).toBe("Doctor");
    expect(formatDoctorDisplayName("   ")).toBeNull();
    expect(formatDoctorDisplayName(null)).toBeNull();
  });

  it("resolves the first usable normalized candidate", () => {
    expect(resolveDoctorDisplayName(null, "Dr. Dr. Emerin John", "emerin@trinity.org")).toBe(
      "Dr. Emerin John",
    );
    expect(resolveDoctorDisplayName("", undefined, "emerin@trinity.org")).toBe(
      "emerin@trinity.org",
    );
    expect(resolveDoctorDisplayName(null, "")).toBe("Doctor");
  });
});
