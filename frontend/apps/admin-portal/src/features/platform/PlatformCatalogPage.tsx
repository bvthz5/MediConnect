import type { PlatformSpecializationItem } from "@mediconnect/shared-types";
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
  const [activeFilter, setActiveFilter] = useState("");
  const [page, setPage] = useState(1);
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<PlatformSpecializationItem | null>(null);
  const [specName, setSpecName] = useState("");
  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const params: Record<string, string> = { page: String(page), page_size: "15" };
  if (search.trim()) params.search = search.trim();
  if (activeFilter) params.is_active = activeFilter;

  const query = useQuery({
    queryKey: platformKeys.specializations(params),
    queryFn: () => fetchPlatformSpecializations(params),
  });

  const createMutation = useMutation({
    mutationFn: () => createPlatformSpecialization({ specialization_name: specName.trim() }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.specializationsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll });
      setCreateOpen(false);
      setSpecName("");
      setBanner({
        kind: "success",
        message: `Global specialization "${created.specialization_name}" created.`,
      });
    },
  });

  const editMutation = useMutation({
    mutationFn: (input: { specializationId: number; specializationName: string }) =>
      updatePlatformSpecialization(input.specializationId, {
        specialization_name: input.specializationName.trim(),
      }),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.specializationsAll });
      setEditing(null);
      setSpecName("");
      setBanner({
        kind: "success",
        message: `Global specialization renamed to "${updated.specialization_name}".`,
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
            setEditing(null);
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

      <div className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search global specializations"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search specialization name..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          aria-label="Filter specializations by status"
          value={activeFilter}
          onChange={(e) => {
            setActiveFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="true">Active</option>
          <option value="false">Inactive</option>
        </select>
      </div>

      {query.isLoading ? (
        <StatePanel
          variant="loading"
          title="Loading catalog"
          description="Fetching global specializations..."
        />
      ) : query.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load catalog"
          description={extractPlatformError(query.error, "Failed to load catalog.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No specializations"
          description="Add a specialization to the global catalog."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
              <tr>
                <th className="px-4 py-3">Specialization</th>
                <th className="px-4 py-3">Hospital Adoption</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((item) => (
                <tr key={item.specialization_id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-medium text-slate-900">
                    {item.specialization_name}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {item.hospital_count} {item.hospital_count === 1 ? "hospital" : "hospitals"}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge tone={item.is_active ? "success" : "neutral"}>
                      {item.is_active ? "Active" : "Inactive"}
                    </StatusBadge>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          editMutation.reset();
                          setEditing(item);
                          setSpecName(item.specialization_name);
                        }}
                        className="rounded px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          toggleMutation.mutate({
                            specializationId: item.specialization_id,
                            nextActive: !item.is_active,
                          })
                        }
                        className="rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                      >
                        {item.is_active ? "Deactivate" : "Activate"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <span>
              Page {data.page} of {data.total_pages} ({data.total} total)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={data.page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={data.page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {(createOpen || editing !== null) && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">
              {editing ? "Rename Global Specialization" : "New Global Specialization"}
            </h3>
            {(createMutation.isError || editMutation.isError) && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractPlatformError(
                  createMutation.error ?? editMutation.error,
                  "Unable to save specialization.",
                )}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (editing) {
                  editMutation.mutate({
                    specializationId: editing.specialization_id,
                    specializationName: specName,
                  });
                } else {
                  createMutation.mutate();
                }
              }}
              className="mt-4 space-y-4"
            >
              <div>
                <label
                  htmlFor="global-spec-name"
                  className="block text-xs font-medium text-slate-700"
                >
                  Specialization Name
                </label>
                <input
                  id="global-spec-name"
                  required
                  value={specName}
                  onChange={(e) => setSpecName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setCreateOpen(false);
                    setEditing(null);
                  }}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending || editMutation.isPending}
                  className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
                >
                  {createMutation.isPending || editMutation.isPending ? "Saving..." : "Save"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
