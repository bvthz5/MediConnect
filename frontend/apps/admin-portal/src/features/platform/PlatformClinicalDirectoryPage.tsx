import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { AdminIcon } from "../../components/AdminIcon";
import { ClinicalDepartmentsTab } from "./clinical/ClinicalDepartmentsTab";
import { ClinicalDoctorsTab } from "./clinical/ClinicalDoctorsTab";
import { ClinicalSpecializationsTab } from "./clinical/ClinicalSpecializationsTab";
import {
  formatNumber,
  PageHeader,
  SegmentedTabs,
  SemanticBadge,
} from "./components/PlatformPrimitives";
import { fetchPlatformHospitals, platformKeys } from "./platformApi";

type ClinicalTab = "departments" | "doctors" | "specializations";

function parseTab(raw: string | null): ClinicalTab {
  if (raw === "doctors") return "doctors";
  if (raw === "specializations") return "specializations";
  return "departments";
}

function parseHospitalId(raw: string | null): number | null {
  if (!raw) return null;
  const num = Number(raw);
  return Number.isInteger(num) && num > 0 ? num : null;
}

export function PlatformClinicalDirectoryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = parseTab(searchParams.get("tab"));
  const selectedHospitalId = parseHospitalId(searchParams.get("hospitalId"));

  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals({
      page: "1",
      page_size: "100",
      sort_by: "hospital_name",
      sort_dir: "asc",
    }),
    queryFn: () =>
      fetchPlatformHospitals({
        page: "1",
        page_size: "100",
        sort_by: "hospital_name",
        sort_dir: "asc",
      }),
  });

  const hospitals = hospitalsQuery.data?.items ?? [];
  const selectedHospital =
    selectedHospitalId !== null
      ? (hospitals.find((h) => h.hospital_id === selectedHospitalId) ?? null)
      : null;

  const updateParams = (updates: { tab?: ClinicalTab; hospitalId?: number | null }) => {
    const next = new URLSearchParams(searchParams);
    if (updates.tab !== undefined) {
      next.set("tab", updates.tab);
    }
    if (updates.hospitalId !== undefined) {
      if (updates.hospitalId === null) {
        next.delete("hospitalId");
      } else {
        next.set("hospitalId", String(updates.hospitalId));
      }
    }
    setSearchParams(next, { replace: true });
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Clinical Administration"
        title="Clinical Directory"
        description="Hospital-aware management of clinical departments, shared multi-hospital doctor profiles, and the canonical specialization catalogue."
      />

      {/* Mandatory Hospital Context Selector Bar */}
      <div className="flex flex-col gap-3 rounded-lg border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-md bg-teal-50 text-teal-700">
              <AdminIcon name="building" className="h-4 w-4" />
            </span>
            <div>
              <label
                htmlFor="clinical-hospital-scope"
                className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500"
              >
                Hospital Context Scope
              </label>
              <select
                id="clinical-hospital-scope"
                value={selectedHospitalId ? String(selectedHospitalId) : "all"}
                onChange={(e) => {
                  const val = e.target.value;
                  updateParams({ hospitalId: val === "all" ? null : Number(val) });
                }}
                className="mt-0.5 min-w-[240px] rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-semibold text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              >
                <option value="all">All Hospitals (Platform Overview)</option>
                {hospitals.map((h) => (
                  <option key={h.hospital_id} value={String(h.hospital_id)}>
                    {h.hospital_name} ({h.hospital_code}) — {h.hospital_status}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedHospital ? (
            <div className="flex flex-wrap items-center gap-2 border-l border-slate-200 pl-3 text-xs">
              <SemanticBadge>{selectedHospital.hospital_status}</SemanticBadge>
              <span className="tabular-nums text-slate-600">
                {formatNumber(selectedHospital.department_count ?? 0)} depts ·{" "}
                {formatNumber(selectedHospital.doctor_count ?? 0)} doctors ·{" "}
                {formatNumber(selectedHospital.specialization_count ?? 0)} specs
              </span>
            </div>
          ) : (
            <div className="border-l border-slate-200 pl-3 text-xs text-slate-500">
              Viewing cross-hospital directory across{" "}
              <strong className="font-semibold text-slate-800">{formatNumber(hospitals.length)}</strong>{" "}
              registered {hospitals.length === 1 ? "hospital" : "hospitals"}. Select a specific
              hospital to manage its isolated directory and specialization adoption.
            </div>
          )}
        </div>

        {selectedHospital && (
          <div className="flex shrink-0 items-center gap-2">
            <Link
              to={`/platform/hospitals/${selectedHospital.hospital_id}`}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              Hospital Profile →
            </Link>
            <button
              type="button"
              onClick={() => updateParams({ hospitalId: null })}
              className="rounded-md px-2.5 py-1.5 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              Show All Hospitals
            </button>
          </div>
        )}
      </div>

      {/* Clinical Directory Section Tabs */}
      <SegmentedTabs
        tabs={[
          { id: "departments" as const, label: "Departments", icon: "layers" as const },
          { id: "doctors" as const, label: "Doctors", icon: "stethoscope" as const },
          { id: "specializations" as const, label: "Specializations", icon: "activity" as const },
        ]}
        activeTab={activeTab}
        onChange={(nextTab) => updateParams({ tab: nextTab })}
        ariaLabel="Clinical directory sections"
      />

      <div key={`${activeTab}-${selectedHospitalId ?? "all"}`} className="mc-tab-enter">
        {activeTab === "departments" && (
          <ClinicalDepartmentsTab
            selectedHospitalId={selectedHospitalId}
            selectedHospital={selectedHospital}
            hospitals={hospitals}
          />
        )}
        {activeTab === "doctors" && (
          <ClinicalDoctorsTab
            selectedHospitalId={selectedHospitalId}
            selectedHospital={selectedHospital}
            hospitals={hospitals}
          />
        )}
        {activeTab === "specializations" && (
          <ClinicalSpecializationsTab
            selectedHospitalId={selectedHospitalId}
            selectedHospital={selectedHospital}
          />
        )}
      </div>
    </div>
  );
}
