import { useCallback, useRef, type PointerEvent, type ReactNode } from "react";

export interface DoctorLoginLayoutProps {
  brandPanel: ReactNode;
  children: ReactNode;
}

/** Responsive split-screen layout for the Doctor Portal authentication experience. */
export function DoctorLoginLayout({ brandPanel, children }: DoctorLoginLayoutProps) {
  const authPanelRef = useRef<HTMLElement | null>(null);
  const authCardContainerRef = useRef<HTMLDivElement | null>(null);

  const handlePointerMove = useCallback((event: PointerEvent<HTMLElement>) => {
    if (event.pointerType === "touch") {
      return;
    }
    const panel = authPanelRef.current;
    if (!panel) {
      return;
    }
    const rect = panel.getBoundingClientRect();
    panel.style.setProperty("--mc-spot-x", `${event.clientX - rect.left}px`);
    panel.style.setProperty("--mc-spot-y", `${event.clientY - rect.top}px`);

    const isOverCard = Boolean(
      authCardContainerRef.current &&
        authCardContainerRef.current.contains(event.target as Node),
    );
    panel.style.setProperty("--mc-spot-opacity", isOverCard ? "0" : "1");
  }, []);

  const handlePointerLeave = useCallback(() => {
    authPanelRef.current?.style.setProperty("--mc-spot-opacity", "0");
  }, []);

  return (
    <div className="flex min-h-screen w-full flex-col overflow-x-hidden bg-[#F5F8FC] md:flex-row lg:min-h-screen">
      <a
        href="#doctor-auth-main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-[#10243A] focus:px-3.5 focus:py-2 focus:text-xs focus:font-medium focus:text-white focus:shadow-lg"
      >
        Skip to sign in
      </a>

      {brandPanel}

      <main
        id="doctor-auth-main"
        ref={authPanelRef}
        onPointerMove={handlePointerMove}
        onPointerLeave={handlePointerLeave}
        className="relative flex w-full min-w-0 flex-1 flex-col items-center justify-center overflow-hidden px-4 py-8 sm:px-8 sm:py-10 md:w-[54%] md:px-10 lg:w-[44%] lg:px-12"
      >
        <div
          aria-hidden="true"
          className="mc-auth-grid pointer-events-none absolute inset-0 opacity-65"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(37,99,235,0.06)_0%,transparent_58%)]"
        />
        <div
          aria-hidden="true"
          data-testid="doctor-auth-cursor-glow"
          className="mc-auth-spotlight-sheen pointer-events-none absolute inset-0 z-0"
        />

        <div ref={authCardContainerRef} className="relative z-10 flex w-full justify-center">
          {children}
        </div>

        <footer className="relative z-10 mt-8 text-center text-[11px] text-[#64748B] md:hidden">
          <p>Empowering healthcare professionals through connected care.</p>
          <p className="mt-1">© 2026 MediConnect</p>
        </footer>
      </main>
    </div>
  );
}
