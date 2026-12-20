import { useTenantContext } from "@mediconnect/ui";
import { Suspense, useEffect, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAdminAuth } from "../auth/useAdminAuth";
import { AdminIcon } from "../components/AdminIcon";
import { SessionSecurityGuard } from "../features/auth/SessionSecurityGuard";
import { HospitalNotificationCenter } from "../features/hospital/HospitalNotificationCenter";
import { ToastProvider } from "../features/platform/components/ToastProvider";
import { AdminRouteGuard } from "../routes/AdminRouteGuard";
import { AdminHeader } from "./AdminHeader";
import { HospitalAdminSidebar } from "./HospitalAdminSidebar";
import { resolveHospitalBreadcrumbs, resolveHospitalNavItem } from "./hospitalNavigation";

export function HospitalAdminLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    displayName,
    principal,
    availableWorkspaces,
    selectWorkspace,
    signOut,
  } = useAdminAuth();
  const { selectedHospital, selectedHospitalId, authorizedHospitals } = useTenantContext();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  useEffect(() => {
    selectWorkspace("hospital");
  }, [selectWorkspace]);

  const navItem = resolveHospitalNavItem(location.pathname);
  const hospitalName = selectedHospital?.hospital_name ?? null;
  const hospitalCode = selectedHospital?.hospital_code ?? null;
  const breadcrumbs = resolveHospitalBreadcrumbs(location.pathname, hospitalName);
  const mfaVerified = principal?.mfa_verified === true;
  const roles = principal?.roles ?? [];
  const canSwitchWorkspace = availableWorkspaces.length > 1;
  // Show interactive Hospital Switcher ONLY when user holds >1 authorized hospital membership
  // and has already chosen an active hospital (otherwise the route guard displays its own picker).
  const showMultiHospitalSwitcher =
    authorizedHospitals.length > 1 && selectedHospitalId !== null;

  return (
    <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="hospital">
      <ToastProvider>
        <SessionSecurityGuard />
        <div className="flex min-h-screen overflow-x-clip bg-[#F4F8F8] text-[#0F242C]">
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-[#06272E] focus:px-3.5 focus:py-2 text-sm text-white"
          >
            Skip to main content
          </a>

          <HospitalAdminSidebar
            collapsed={sidebarCollapsed}
            onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
            mobileOpen={mobileDrawerOpen}
            onCloseMobile={() => setMobileDrawerOpen(false)}
            hospitalName={hospitalName}
            hospitalCode={hospitalCode}
            displayName={displayName}
            roles={roles}
            mfaVerified={mfaVerified}
            onSignOut={() => void signOut()}
          />

          <div className="flex min-w-0 flex-1 flex-col">
            <AdminHeader
              pageTitle={navItem.label}
              pageDescription={navItem.description}
              workspaceLabel={hospitalName ?? "Hospital Operations"}
              breadcrumbs={breadcrumbs}
              showHospitalSelector={showMultiHospitalSwitcher}
              canSwitchWorkspace={canSwitchWorkspace}
              onSwitchWorkspace={() => {
                selectWorkspace(null);
                navigate("/");
              }}
              headerActions={
                <div className="flex items-center gap-2">
                  {selectedHospital && !showMultiHospitalSwitcher && (
                    <span
                      title={`${selectedHospital.hospital_name} (${selectedHospital.hospital_code})`}
                      className="hidden items-center gap-1.5 rounded-md border border-teal-200/90 bg-teal-50/70 px-2.5 py-1 text-xs font-medium text-teal-900 sm:inline-flex"
                    >
                      <AdminIcon name="building" className="h-3.5 w-3.5 text-teal-700" />
                      <span className="max-w-[180px] truncate">{selectedHospital.hospital_name}</span>
                    </span>
                  )}
                  <HospitalNotificationCenter />
                </div>
              }
              displayName={displayName}
              roles={roles}
              mfaVerified={mfaVerified}
              onOpenMobileMenu={() => setMobileDrawerOpen(true)}
              onSignOut={() => void signOut()}
            />

            <main
              id="main-content"
              className="mc-page-enter mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-7"
            >
              <Suspense
                fallback={
                  <div
                    role="status"
                    aria-label="Loading hospital module"
                    className="flex min-h-[200px] items-center justify-center p-6 text-xs font-medium text-slate-500"
                  >
                    Loading module...
                  </div>
                }
              >
                <Outlet />
              </Suspense>
            </main>
          </div>
        </div>
      </ToastProvider>
    </AdminRouteGuard>
  );
}
