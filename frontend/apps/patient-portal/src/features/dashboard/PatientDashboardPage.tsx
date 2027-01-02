import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { usePatientAuth } from "../../auth/PatientAuthContext";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import {
  ArrowRightIcon,
  BellIcon,
  CalendarIcon,
  FileTextIcon,
  HelpCircleIcon,
  HospitalIcon,
  PillIcon,
  SettingsIcon,
  SparklesIcon,
  StethoscopeIcon,
  UserIcon,
  VideoIcon,
} from "../../components/ui/Icons";
import { EmptyState, ErrorState, ProgressIndicator } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

function getTimeGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function formatDateTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function PatientDashboardPage() {
  const { principal } = usePatientAuth();

  const dashboardQuery = useQuery({
    queryKey: ["patient-dashboard", principal?.user_id ?? "none"],
    queryFn: () => patientApiClient.getPatientDashboard(),
    retry: false,
  });

  if (dashboardQuery.isPending) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Loading dashboard">
        <SkeletonLoader className="h-28 w-full" />
        <SkeletonLoader className="h-44 w-full" />
        <div className="grid gap-4 sm:grid-cols-2">
          <SkeletonLoader className="h-32 w-full" />
          <SkeletonLoader className="h-32 w-full" />
        </div>
      </div>
    );
  }

  if (dashboardQuery.isError || !dashboardQuery.data) {
    return (
      <ErrorState
        title="Unable to load your dashboard"
        description={
          dashboardQuery.error instanceof Error
            ? dashboardQuery.error.message
            : "Please check your connection and try again."
        }
        onRetry={() => void dashboardQuery.refetch()}
      />
    );
  }

  const { patient, statistics, next_appointment, unread_notifications_count, recent_notifications } =
    dashboardQuery.data;

  const todayFormatted = new Date().toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  });

  const firstName = patient.first_name || patient.display_name || "there";
  const showProfileCompletion = patient.profile_completion < 100;

  const statCards = [
    {
      label: "Upcoming visits",
      value: statistics.upcoming_appointments,
      to: "/appointments",
      icon: CalendarIcon,
      iconBg: "bg-indigo-50 text-indigo-600",
      borderHover: "hover:border-indigo-200",
    },
    {
      label: "Total visits",
      value: statistics.total_appointments,
      to: "/appointments",
      icon: StethoscopeIcon,
      iconBg: "bg-sky-50 text-sky-600",
      borderHover: "hover:border-sky-200",
    },
    {
      label: "Prescriptions",
      value: statistics.prescriptions,
      to: "/prescriptions",
      icon: PillIcon,
      iconBg: "bg-amber-50 text-amber-600",
      borderHover: "hover:border-amber-200",
    },
    {
      label: "Health records",
      value: statistics.medical_records,
      to: "/medical-records",
      icon: FileTextIcon,
      iconBg: "bg-emerald-50 text-emerald-600",
      borderHover: "hover:border-emerald-200",
    },
  ] as const;

  const quickActions = [
    {
      title: "Find doctors",
      description: "Search active doctors by hospital, specialty, or video visit.",
      to: "/doctors",
      icon: StethoscopeIcon,
      badgeClass: "bg-sky-50 text-sky-600",
    },
    {
      title: "Explore hospitals",
      description: "Browse participating hospitals, departments, and locations.",
      to: "/hospitals",
      icon: HospitalIcon,
      badgeClass: "bg-cyan-50 text-cyan-600",
    },
    {
      title: "My appointments",
      description: "Book available slots and manage your scheduled visits.",
      to: "/appointments",
      icon: CalendarIcon,
      badgeClass: "bg-indigo-50 text-indigo-600",
    },
    {
      title: "Telehealth video visits",
      description: "Join live video calls with your doctor right inside MediConnect.",
      to: "/telehealth",
      icon: VideoIcon,
      badgeClass: "bg-emerald-50 text-emerald-600",
    },
    {
      title: "AI Care Assistant",
      description: "Ask questions about symptoms, prescriptions, or visit prep.",
      to: "/ai-assistant",
      icon: SparklesIcon,
      badgeClass: "bg-violet-50 text-violet-600",
    },
    {
      title: "Health records",
      description: "Review finalized consultation summaries from past visits.",
      to: "/medical-records",
      icon: FileTextIcon,
      badgeClass: "bg-teal-50 text-teal-600",
    },
    {
      title: "Prescriptions",
      description: "View issued medications and download PDF prescriptions.",
      to: "/prescriptions",
      icon: PillIcon,
      badgeClass: "bg-amber-50 text-amber-600",
    },
    {
      title: "My profile & consents",
      description: "Update your contact details and reminder preferences.",
      to: "/profile",
      icon: UserIcon,
      badgeClass: "bg-sky-50 text-sky-600",
    },
    {
      title: "Notifications",
      description:
        unread_notifications_count > 0
          ? `You have ${unread_notifications_count} unread update${unread_notifications_count === 1 ? "" : "s"}.`
          : "View your account and visit notifications.",
      to: "/notifications",
      icon: BellIcon,
      badgeClass: "bg-rose-50 text-rose-600",
    },
    {
      title: "Privacy & security",
      description: "Update your password and manage your active session.",
      to: "/settings",
      icon: SettingsIcon,
      badgeClass: "bg-slate-100 text-slate-600",
    },
    {
      title: "Help centre",
      description: "Get assistance with your MediConnect patient account.",
      to: "/help",
      icon: HelpCircleIcon,
      badgeClass: "bg-teal-50 text-teal-600",
    },
  ] as const;

  return (
    <AnimatedPage className="space-y-6">
      {/* Personalized Greeting */}
      <section className="mc-animate-fade-up relative overflow-hidden rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-12 -top-12 h-44 w-44 rounded-full bg-gradient-to-br from-teal-100/60 via-sky-100/50 to-violet-100/40 blur-2xl"
        />
        <div className="relative flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
              {todayFormatted}
            </p>
            <h1 className="mt-1.5 text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
              {getTimeGreeting()}, {firstName}.
            </h1>
            <p className="mt-1.5 text-sm leading-relaxed text-[#526575]">
              Everything for your care — doctors, video visits, prescriptions, and AI guidance — in one calm place.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              to="/doctors"
              className="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-xl bg-[#087F75] px-4 py-2 text-xs font-semibold text-white shadow-2xs transition hover:bg-[#066B63]"
            >
              Find a Doctor
            </Link>
            <Link
              to="/ai-assistant"
              className="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-xl border border-violet-200 bg-violet-50 px-4 py-2 text-xs font-semibold text-violet-700 transition hover:bg-violet-100"
            >
              <SparklesIcon className="h-3.5 w-3.5" />
              Ask AI Assistant
            </Link>
          </div>
        </div>
      </section>

      {/* Colorful White-Tone Stat Cards */}
      <section aria-label="Care summary" className="grid grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-4">
        {statCards.map((card, idx) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.label}
              to={card.to}
              style={{ animationDelay: `${idx * 55}ms` }}
              className={`mc-animate-fade-up mc-card-elevate flex items-center gap-3 rounded-2xl border border-[#E2E8EB] bg-white p-4 shadow-2xs ${card.borderHover}`}
            >
              <span
                className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${card.iconBg}`}
              >
                <Icon className="h-5 w-5" />
              </span>
              <div className="min-w-0">
                <p className="text-xl font-bold leading-tight text-[#12304A]">{card.value}</p>
                <p className="truncate text-xs font-medium text-[#526575]">{card.label}</p>
              </div>
            </Link>
          );
        })}
      </section>

      {/* Profile Completion (only shown when incomplete) */}
      {showProfileCompletion && (
        <section className="rounded-2xl border border-[#087F75]/25 bg-[#EAF7F5]/65 p-5 sm:p-6">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
            <div className="max-w-lg flex-1 space-y-2.5">
              <div>
                <h2 className="text-base font-semibold text-[#12304A]">
                  Complete your patient profile
                </h2>
                <p className="mt-0.5 text-sm text-[#526575]">
                  Add your remaining contact and emergency details so hospitals have accurate
                  information when you visit.
                </p>
              </div>
              <ProgressIndicator value={patient.profile_completion} label="Profile completion" />
            </div>
            <Link
              to="/profile"
              className="inline-flex min-h-[44px] shrink-0 items-center justify-center gap-2 rounded-xl bg-[#087F75] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              Complete profile
              <ArrowRightIcon className="h-4 w-4" />
            </Link>
          </div>
        </section>
      )}

      {/* Main Content Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Column: Next Appointment & Quick Actions */}
        <div className="space-y-6 lg:col-span-7">
          <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
            <div className="flex items-center justify-between gap-3 border-b border-[#E2E8EB] pb-4">
              <div className="flex items-center gap-2.5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-[#EAF7F5] text-[#087F75]">
                  <CalendarIcon className="h-5 w-5" />
                </span>
                <h2 className="text-base font-bold text-[#12304A]">Your next appointment</h2>
              </div>
            </div>

            <div className="mt-5">
              {next_appointment ? (
                <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#E2E8EB] bg-[#F5F8FA] p-5 sm:flex-row sm:items-center">
                  <div className="space-y-1.5">
                    <span className="inline-flex rounded-full bg-[#EAF7F5] px-2.5 py-0.5 text-xs font-semibold text-[#087F75]">
                      {next_appointment.status}
                    </span>
                    <p className="text-base font-bold text-[#12304A]">
                      {next_appointment.doctor_name}
                    </p>
                    <p className="text-sm text-[#526575]">
                      {next_appointment.hospital_name}
                      {next_appointment.department_name
                        ? ` · ${next_appointment.department_name}`
                        : ""}
                    </p>
                    <p className="text-xs font-semibold text-[#087F75]">
                      {formatDateTime(next_appointment.scheduled_at)} &middot;{" "}
                      {next_appointment.appointment_mode === "Online"
                        ? "Online Telehealth"
                        : next_appointment.appointment_mode === "InPerson"
                          ? "In-person"
                          : next_appointment.appointment_mode}
                    </p>
                  </div>
                  <Link
                    to="/appointments"
                    className="inline-flex min-h-[40px] shrink-0 items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-4 py-2 text-xs font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
                  >
                    View details
                  </Link>
                </div>
              ) : (
                <EmptyState
                  title="No upcoming appointments"
                  description="You have no upcoming scheduled visits. Find a doctor to book an available slot."
                  action={
                    <Link
                      to="/doctors"
                      className="inline-flex min-h-[40px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2 text-xs font-semibold text-white hover:bg-[#066B63]"
                    >
                      Find a doctor
                    </Link>
                  }
                />
              )}
            </div>
          </section>

          <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
            <h2 className="text-base font-bold text-[#12304A]">Quick actions</h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {quickActions.map((item, idx) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    style={{ animationDelay: `${Math.min(idx * 35, 280)}ms` }}
                    className="mc-animate-fade-up mc-card-elevate group flex flex-col justify-between rounded-xl border border-[#E2E8EB] bg-white p-4"
                  >
                    <div className="flex items-start gap-3">
                      <span
                        className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition-transform duration-150 group-hover:scale-105 ${item.badgeClass}`}
                      >
                        <Icon className="h-5 w-5" />
                      </span>
                      <div>
                        <p className="text-sm font-semibold text-[#12304A] group-hover:text-[#087F75]">
                          {item.title}
                        </p>
                        <p className="mt-0.5 text-xs leading-relaxed text-[#526575]">
                          {item.description}
                        </p>
                      </div>
                    </div>
                  </Link>
                );
              })}
            </div>
          </section>
        </div>

        {/* Right Column: Recent Activity / Notifications */}
        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs lg:col-span-5">
          <div className="flex items-center justify-between border-b border-[#E2E8EB] pb-4">
            <h2 className="text-base font-bold text-[#12304A]">Recent notifications</h2>
            <Link
              to="/notifications"
              className="text-xs font-semibold text-[#087F75] hover:text-[#066B63]"
            >
              View all &rarr;
            </Link>
          </div>

          {recent_notifications.length === 0 ? (
            <div className="mt-5">
              <EmptyState
                title="You're all caught up"
                description="Account updates and appointment reminders will appear here when available."
              />
            </div>
          ) : (
            <ul className="mt-4 space-y-3">
              {recent_notifications.map((item) => (
                <li
                  key={item.notification_id}
                  className={`rounded-xl border p-3.5 text-sm ${
                    item.is_read
                      ? "border-[#E2E8EB] bg-white text-[#526575]"
                      : "border-[#087F75]/30 bg-[#EAF7F5]/55 text-[#12304A]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#12304A]">{item.notification_type}</span>
                    <span className="rounded-full bg-[#F5F8FA] px-2 py-0.5 text-[11px] font-medium text-[#526575]">
                      {item.channel}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#5F7180]">
                    {formatDateTime(item.created_at)} &middot; {item.status}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </AnimatedPage>
  );
}
