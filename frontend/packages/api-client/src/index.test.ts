import { describe, expect, it } from "vitest";
import { createApiClient, normalizeAxiosError } from "./index";

describe("@mediconnect/api-client", () => {
  it("trims trailing slash on baseURL", () => {
    const client = createApiClient({ baseUrl: "http://localhost:8000///" });
    expect(client.http.defaults.baseURL).toBe("http://localhost:8000");
  });

  it("normalizes unknown errors into ApiRequestError", () => {
    const err = normalizeAxiosError(new Error("Connection refused"));
    expect(err.errorCode).toBe("unexpected_error");
    expect(err.message).toBe("Connection refused");
  });
});
