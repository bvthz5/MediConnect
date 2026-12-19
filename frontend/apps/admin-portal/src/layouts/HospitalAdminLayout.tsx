import { useTenantContext } from "@mediconnect/ui";
import { useEffect, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAdminAuth } from "../auth/AdminAuthContext";
import { AdminRouteGuard } from "../routes/AdminRouteGuard";
import { AdminHeader } from "./AdminHeader";
import { HospitalAdminSidebar } from "./HospitalAdminSidebar";
import { resolveHospitalNavItem } from "./hospitalNavigation";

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
  const { selectedHospitalId } = useTenantContext();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  useEffect(() => {
    selectWorkspace("hospital");
  }, [selectWorkspace]);

  const navItem = resolveHospitalNavItem(location.pathname);
  const mfaVerified = principal?.mfa_verified === true;
  const roles = principal?.roles ?? [];
  const canSwitchWorkspace = availableWorkspaces.length > 1;

  return (
    <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="hospital">
      <div className="flex min-h-screen bg-[#F5F7FB] text-[#14213D]">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-[#0B1428] focus:px-3.5 focus:py-2 text-sm text-white"
        >
          Skip to main content
        </a>

        <HospitalAdminSidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          mobileOpen={mobileDrawerOpen}
          onCloseMobile={() => setMobileDrawerOpen(false)}
          displayName={displayName}
          roles={roles}
          mfaVerified={mfaVerified}
          onSignOut={() => void signOut()}
        />

        <div className="flex min-w-0 flex-1 flex-col">
          <AdminHeader
            pageTitle={navItem.label}
            pageDescription={navItem.description}
            workspaceLabel="Hospital Administration"
            showHospitalSelector={selectedHospitalId !== null}
            canSwitchWorkspace={canSwitchWorkspace}
            onSwitchWorkspace={() => {
              selectWorkspace(null);
              navigate("/");
            }}
            displayName={displayName}
            roles={roles}
            mfaVerified={mfaVerified}
            onOpenMobileMenu={() => setMobileDrawerOpen(true)}
            onSignOut={() => void signOut()}
          />

          <main
            id="main-content"
            className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8"
          >
            <Outlet />
          </main>
        </div>
      </div>
    </AdminRouteGuard>
  );
}
