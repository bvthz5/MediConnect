import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";
import { initializeMsal } from "./auth/msalConfig";
import { enforceAntiClickjacking } from "./auth/sessionSecurity";

enforceAntiClickjacking();

const rootEl = document.getElementById("root");
if (!rootEl) {
  throw new Error("Admin Portal root container (#root) not found.");
}

const root = createRoot(rootEl);

initializeMsal()
  .then((msal) => {
    root.render(
      <StrictMode>
        <App msal={msal} />
      </StrictMode>,
    );
  })
  .catch(() => {
    root.render(
      <StrictMode>
        <div className="mx-auto max-w-xl p-6 text-sm text-rose-700">
          Unable to initialize Hospital Admin Portal authentication. Please refresh and try again.
        </div>
      </StrictMode>,
    );
  });
