import { AdminSidebar, type AdminSidebarProps } from "./AdminSidebar";
import { HOSPITAL_NAV_GROUPS } from "./hospitalNavigation";

export function HospitalAdminSidebar(
  props: Omit<AdminSidebarProps, "navGroups" | "workspaceSubtitle" | "accentTone">,
) {
  return (
    <AdminSidebar
      {...props}
      navGroups={HOSPITAL_NAV_GROUPS}
      workspaceSubtitle="Hospital Administration"
      accentTone="teal"
    />
  );
}
