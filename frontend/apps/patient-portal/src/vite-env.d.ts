/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_ENTRA_EXTERNAL_TENANT_ID?: string;
  readonly VITE_ENTRA_EXTERNAL_TENANT_SUBDOMAIN?: string;
  readonly VITE_ENTRA_EXTERNAL_CLIENT_ID?: string;
  readonly VITE_ENTRA_EXTERNAL_AUTHORITY?: string;
  readonly VITE_ENTRA_EXTERNAL_REDIRECT_URI?: string;
  readonly VITE_ENTRA_API_SCOPE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
