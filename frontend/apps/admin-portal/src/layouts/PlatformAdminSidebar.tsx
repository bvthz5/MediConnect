import { AdminSidebar, type AdminSidebarProps } from "./AdminSidebar";
import { PLATFORM_NAV_GROUPS } from "./platformNavigation";

export function PlatformAdminSidebar(
  props: Omit<AdminSidebarProps, "navGroups" | "workspaceSubtitle" | "accentTone">,
) {
  return (
    <AdminSidebar
      {...props}
      navGroups={PLATFORM_NAV_GROUPS}
      workspaceSubtitle="Platform Administration"
      accentTone="indigo"
    />
  );
}
