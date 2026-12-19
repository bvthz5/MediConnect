import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  createPlatformSpecialization,
  extractPlatformError,
  fetchPlatformSpecializations,
  platformKeys,
  updatePlatformSpecialization,
} from "./platformApi";

export function PlatformCatalogPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [createOpen, setCreateOpen] = useState(false);
  const [specName, setSpecName] = useState("");
  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const params: Record<string, string> = { page: String(page), page_size: "15" };
  if (search.trim()) params.search = search.trim();

  const query = useQuery({
    queryKey: platformKeys.specializations(params),
    queryFn: () => fetchPlatformSpecializations(params),
  });

  const createMutation = useMutation({
    mutationFn: () => createPlatformSpecialization({ specialization_name: specName.trim() }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.specializationsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboard });
      setCreateOpen(false);
      setSpecName("");
      setBanner({
        kind: "success",
        message: `Global specialization "${created.specialization_name}" created.`,
      });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { specializationId: number; nextActive: boolean }) =>
      updatePlatformSpecialization(input.specializationId, { is_active: input.nextActive }),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.specializationsAll });
      setBanner({
        kind: "success",
        message: `Global specialization "${updated.specialization_name}" ${updated.is_active ? "activated" : "deactivated"}.`,
      });
    },
  });

  const data = query.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Global Specialization Catalog</h2>
          <p className="mt-1 text-sm text-slate-600">
            Maintain canonical clinical specializations shared across all MediConnect hospitals.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            createMutation.reset();
            setSpecName("");
            setCreateOpen(true);
          }}
          className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800"
        >
          New Catalog Specialization
        </button>
      </div>

      {banner && (
        <div
          role={banner.kind === "error" ? "alert" : "status"}
          className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          <span>{banner.message}</span>
          <button type="button" onClick={() => setBanner(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search global specializations"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search global specialization catalog..."
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      {query.isLoading ? (
        <StatePanel variant="loading" title="Loading catalog" description="Fetching specializations..." />
      ) : query.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load catalog"
          description={extractPlatformError(query.error, "Failed to load specializations.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel variant="empty" title="No global specializations" description="Add one to begin." />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
              <tr>
                <th className="px-4 py-3">ID</th>
                <th className="px-4 py-3">Specialization Name</th>
                <th className="px-4 py-3">Catalog Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((s) => (
                <tr key={s.specialization_id}>
                  <td className="px-4 py-3 text-slate-500">#{s.specialization_id}</td>
                  <td className="px-4 py-3 font-medium text-slate-900">{s.specialization_name}</td>
                  <td className="px-4 py-3">
                    <StatusBadge tone={s.is_active ? "success" : "neutral"}>
                      {s.is_active ? "Active" : "Inactive"}
                    </StatusBadge>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() =>
                        toggleMutation.mutate({
                          specializationId: s.specialization_id,
                          nextActive: !s.is_active,
                        })
                      }
                      className="rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                    >
                      {s.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {createOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">New Catalog Specialization</h3>
            {createMutation.isError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractPlatformError(createMutation.error, "Unable to create specialization.")}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                createMutation.mutate();
              }}
              className="mt-4 space-y-4"
            >
              <div>
                <label htmlFor="global_spec_name" className="block text-sm font-medium text-slate-700">
                  Specialization Name
                </label>
                <input
                  id="global_spec_name"
                  required
                  minLength={2}
                  value={specName}
                  onChange={(e) => setSpecName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending}
                  className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white"
                >
                  Create
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
