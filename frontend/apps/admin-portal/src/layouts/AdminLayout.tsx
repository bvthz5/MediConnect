import { useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { useAdminAuth } from "../auth/AdminAuthContext";
import { AdminRouteGuard } from "../routes/AdminRouteGuard";
import { AdminHeader } from "./AdminHeader";
import { AdminSidebar } from "./AdminSidebar";
import { resolveAdminNavItem } from "./adminNavigation";

export function AdminLayout() {
  const location = useLocation();
  const { displayName, principal, signOut } = useAdminAuth();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  const navItem = resolveAdminNavItem(location.pathname);
  const mfaVerified = principal?.mfa_verified === true;
  const roles = principal?.roles ?? [];

  return (
    <AdminRouteGuard requireHospitalContext={false}>
      <div className="flex min-h-screen bg-[#F5F7FB] text-[#14213D]">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-[#0B1428] focus:px-3.5 focus:py-2 text-sm text-white"
        >
          Skip to main content
        </a>

        <AdminSidebar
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
