import { useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { useAdminAuth } from "../auth/AdminAuthContext";
import { AdminRouteGuard } from "../routes/AdminRouteGuard";
import { AdminHeader } from "./AdminHeader";
import { ADMIN_NAV_ITEMS, AdminSidebar } from "./AdminSidebar";

function resolvePageTitle(pathname: string): string {
  const match = ADMIN_NAV_ITEMS.find((item) => item.to === pathname);
  return match?.label ?? "Dashboard";
}

export function AdminLayout() {
  const location = useLocation();
  const { displayName, signOut } = useAdminAuth();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  const pageTitle = resolvePageTitle(location.pathname);

  return (
    <AdminRouteGuard>
      <div className="flex min-h-screen bg-slate-50 text-slate-900">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-[#0B132B] focus:px-3 py-2 text-sm text-white"
        >
          Skip to main content
        </a>

        <AdminSidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          mobileOpen={mobileDrawerOpen}
          onCloseMobile={() => setMobileDrawerOpen(false)}
          displayName={displayName}
          onSignOut={() => void signOut()}
        />

        <div className="flex min-w-0 flex-1 flex-col">
          <AdminHeader
            pageTitle={pageTitle}
            displayName={displayName}
            onOpenMobileMenu={() => setMobileDrawerOpen(true)}
            onSignOut={() => void signOut()}
          />

          <main
            id="main-content"
            className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8"
          >
            <Outlet />
          </main>
        </div>
      </div>
    </AdminRouteGuard>
  );
}
