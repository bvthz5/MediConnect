import { HospitalSelector, useTenantContext } from "@mediconnect/ui";
import { Navigate, useNavigate } from "react-router-dom";
import { useAdminAuth } from "../../auth/AdminAuthContext";
import { AdminIcon } from "../../components/AdminIcon";
import { AdminRouteGuard } from "../../routes/AdminRouteGuard";

export function WorkspaceSelectionPage() {
  const navigate = useNavigate();
  const {
    displayName,
    isSuperAdmin,
    isHospitalAdmin,
    activeWorkspace,
    selectWorkspace,
    signOut,
  } = useAdminAuth();
  const { authorizedHospitals, selectedHospitalId } = useTenantContext();

  const content = () => {
    if (isSuperAdmin && !isHospitalAdmin) {
      return <Navigate to="/platform/dashboard" replace />;
    }
    if (isHospitalAdmin && !isSuperAdmin) {
      return <Navigate to="/hospital/dashboard" replace />;
    }
    if (activeWorkspace === "platform") {
      return <Navigate to="/platform/dashboard" replace />;
    }
    if (activeWorkspace === "hospital") {
      return <Navigate to="/hospital/dashboard" replace />;
    }

    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#F5F7FB] px-4 py-12 text-[#14213D]">
        <div className="w-full max-w-3xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#E5EAF1] bg-white p-6 shadow-sm">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
                Dual-Role Administrator Session
              </p>
              <h1 className="mt-1 text-2xl font-semibold text-slate-900">
                Select Administration Workspace
              </h1>
              <p className="mt-1 text-sm text-slate-600">
                Signed in as <span className="font-medium text-slate-900">{displayName ?? "Administrator"}</span>.
                Choose the workspace you want to operate in.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void signOut()}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Sign Out
            </button>
          </div>

          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <div className="flex flex-col justify-between rounded-2xl border border-indigo-200 bg-white p-6 shadow-sm">
              <div>
                <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                  <AdminIcon name="shieldCheck" className="h-5 w-5" />
                </div>
                <h2 className="mt-4 text-lg font-semibold text-slate-900">
                  Platform Administration
                </h2>
                <p className="mt-2 text-sm text-slate-600">
                  Manage registered hospitals, HospitalAdmin memberships, global specialization
                  catalogs, and platform-wide audit logs.
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  selectWorkspace("platform");
                  navigate("/platform/dashboard");
                }}
                className="mt-6 w-full rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-800"
              >
                Enter Platform Workspace
              </button>
            </div>

            <div className="flex flex-col justify-between rounded-2xl border border-teal-200 bg-white p-6 shadow-sm">
              <div>
                <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
                  <AdminIcon name="building" className="h-5 w-5" />
                </div>
                <h2 className="mt-4 text-lg font-semibold text-slate-900">
                  Hospital Administration
                </h2>
                <p className="mt-2 text-sm text-slate-600">
                  Manage departments, specialization assignments, hospital configuration, and
                  hospital-scoped operational dashboards.
                </p>
                {authorizedHospitals.length > 0 && (
                  <div className="mt-4">
                    <HospitalSelector />
                  </div>
                )}
              </div>
              <button
                type="button"
                disabled={authorizedHospitals.length === 0 || selectedHospitalId === null}
                onClick={() => {
                  selectWorkspace("hospital");
                  navigate("/hospital/dashboard");
                }}
                className="mt-6 w-full rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-medium text-white hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {authorizedHospitals.length === 0
                  ? "No Active Hospital Membership"
                  : selectedHospitalId === null
                    ? "Select a Hospital Above"
                    : "Enter Hospital Workspace"}
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  };

  return <AdminRouteGuard requireHospitalContext={false}>{content()}</AdminRouteGuard>;
}
