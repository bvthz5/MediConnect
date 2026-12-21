import { Suspense, useEffect, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAdminAuth } from "../auth/useAdminAuth";
import { SessionSecurityGuard } from "../features/auth/SessionSecurityGuard";
import { PlatformNotificationCenter } from "../features/platform/components/PlatformNotificationCenter";
import { ToastProvider } from "../features/platform/components/ToastProvider";
import { AdminRouteGuard } from "../routes/AdminRouteGuard";
import { AdminHeader } from "./AdminHeader";
import { PlatformAdminSidebar } from "./PlatformAdminSidebar";
import { resolvePlatformBreadcrumbs, resolvePlatformNavItem } from "./platformNavigation";

export function PlatformAdminLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    displayName,
    principal,
    availableWorkspaces,
    selectWorkspace,
    signOut,
  } = useAdminAuth();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  useEffect(() => {
    selectWorkspace("platform");
  }, [selectWorkspace]);

  const navItem = resolvePlatformNavItem(location.pathname);
  const breadcrumbs = resolvePlatformBreadcrumbs(location.pathname);
  const mfaVerified = principal?.mfa_verified === true;
  const roles = principal?.roles ?? [];
  const canSwitchWorkspace = availableWorkspaces.length > 1;

  return (
    <AdminRouteGuard requireHospitalContext={false} requiredWorkspace="platform">
      <ToastProvider>
        <SessionSecurityGuard />
        <div className="flex min-h-screen overflow-x-clip bg-[#F6F8FB] text-slate-900">
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-[#0B1528] focus:px-3.5 focus:py-2 text-sm text-white"
          >
            Skip to main content
          </a>

          <PlatformAdminSidebar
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
              workspaceLabel="Platform Administration"
              breadcrumbs={breadcrumbs}
              headerActions={<PlatformNotificationCenter />}
              showHospitalSelector={false}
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
              key={location.pathname}
              className="mc-page-enter mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8"
            >
              <Suspense
                fallback={
                  <div
                    role="status"
                    aria-label="Loading platform module"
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
