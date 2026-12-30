import { Component, type ErrorInfo, type ReactNode } from "react";

interface DoctorErrorBoundaryProps {
  children: ReactNode;
}

interface DoctorErrorBoundaryState {
  hasError: boolean;
}

export class DoctorErrorBoundary extends Component<
  DoctorErrorBoundaryProps,
  DoctorErrorBoundaryState
> {
  constructor(props: DoctorErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): DoctorErrorBoundaryState {
    return { hasError: true };
  }

  override componentDidCatch(_error: Error, _info: ErrorInfo): void {
    // Error details intentionally not dumped to UI to prevent leaking sensitive context.
  }

  override render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="mx-auto my-12 max-w-lg rounded-2xl border border-rose-200 bg-white p-6 text-center shadow-sm"
        >
          <h1 className="text-lg font-semibold text-[#12304A]">
            Something went wrong in the Doctor Workspace
          </h1>
          <p className="mt-2 text-sm text-[#526575]">
            An unexpected rendering error occurred. Your clinical data on the server is safe.
          </p>
          <div className="mt-5 flex justify-center gap-3">
            <button
              type="button"
              onClick={() => this.setState({ hasError: false })}
              className="rounded-lg border border-[#E2E8EB] bg-white px-4 py-2 text-xs font-semibold text-[#12304A] hover:bg-slate-50"
            >
              Try Again
            </button>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="rounded-lg bg-[#087F75] px-4 py-2 text-xs font-semibold text-white hover:bg-[#066B63]"
            >
              Reload Workspace
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
