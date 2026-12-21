import type {
  PlatformHospitalSummary,
  PlatformSpecializationItem,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AdminIcon } from "../../../components/AdminIcon";
import {
  EmptyState,
  ErrorState,
  FilterBar,
  formatNumber,
  FormModal,
  PaginationBar,
  SemanticBadge,
  TableSkeleton,
} from "../components/PlatformPrimitives";
import { useToast } from "../components/ToastProvider";
import {
  adoptHospitalSpecialization,
  createPlatformSpecialization,
  extractPlatformError,
  fetchHospitalSpecializationsAdoption,
  fetchPlatformSpecializations,
  platformKeys,
  toggleHospitalSpecialization,
  updatePlatformSpecialization,
} from "../platformApi";

export function ClinicalSpecializationsTab({
  selectedHospitalId,
  selectedHospital,
}: {
  selectedHospitalId: number | null;
  selectedHospital: PlatformHospitalSummary | null;
}) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  // Keep global catalog, hospital adoption, and hospital-local specializations strictly separate
  const [viewMode, setViewMode] = useState<"hospital" | "global" | "local">(
    selectedHospitalId ? "hospital" : "global",
  );
  const effectiveView =
    viewMode === "hospital" && selectedHospitalId === null ? "global" : viewMode;

  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [page, setPage] = useState(1);
  const [expandedSpecId, setExpandedSpecId] = useState<number | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<PlatformSpecializationItem | null>(null);
  const [specName, setSpecName] = useState("");

  const globalParams: Record<string, string> = {
    page: String(page),
    page_size: "15",
    source_type: effectiveView === "local" ? "HospitalLocal" : "Global",
  };
  if (search.trim()) globalParams.search = search.trim();
  if (activeFilter) globalParams.is_active = activeFilter;

  const globalQuery = useQuery({
    queryKey: platformKeys.specializations(globalParams),
    queryFn: () => fetchPlatformSpecializations(globalParams),
    enabled: effectiveView === "global" || effectiveView === "local",
  });

  const adoptionQuery = useQuery({
    queryKey: platformKeys.hospitalSpecAdoption(selectedHospitalId ?? 0),
    queryFn: () => fetchHospitalSpecializationsAdoption(selectedHospitalId ?? 0),
    enabled: effectiveView === "hospital" && selectedHospitalId !== null,
  });

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: platformKeys.specializationsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalSpecAdoptionAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      ...(selectedHospitalId
        ? [
            queryClient.invalidateQueries({
              queryKey: platformKeys.hospitalDetail(selectedHospitalId),
            }),
          ]
        : []),
    ]);
  };

  const createMutation = useMutation({
    mutationFn: () => createPlatformSpecialization({ specialization_name: specName.trim() }),
    onSuccess: async (created) => {
      await invalidate();
      setModalOpen(false);
      setSpecName("");
      pushToast({
        tone: "success",
        title: "Canonical specialization added",
        description: `"${created.specialization_name}" is now available in the global catalog.`,
      });
    },
  });

  const editMutation = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) =>
      updatePlatformSpecialization(id, { specialization_name: name.trim() }),
    onSuccess: async (updated) => {
      await invalidate();
      setEditing(null);
      setModalOpen(false);
      setSpecName("");
      pushToast({
        tone: "success",
        title: "Specialization renamed",
        description: `Updated canonical name to "${updated.specialization_name}".`,
      });
    },
  });

  const globalToggleMutation = useMutation({
    mutationFn: ({ id, isActive }: { id: number; isActive: boolean }) =>
      updatePlatformSpecialization(id, { is_active: isActive }),
    onSuccess: async (updated) => {
      await invalidate();
      pushToast({
        tone: "success",
        title: updated.is_active ? "Global specialization enabled" : "Global specialization disabled",
        description: updated.specialization_name,
      });
    },
  });

  const adoptMutation = useMutation({
    mutationFn: ({
      hospitalId,
      specializationId,
      adopted,
      nextActive,
    }: {
      hospitalId: number;
      specializationId: number;
      adopted: boolean;
      nextActive: boolean;
    }) =>
      adopted
        ? toggleHospitalSpecialization(hospitalId, specializationId, nextActive)
        : adoptHospitalSpecialization(hospitalId, specializationId),
    onSuccess: async (res) => {
      await invalidate();
      pushToast({
        tone: "success",
        title: res.hospital_is_active ? "Hospital specialization enabled" : "Hospital specialization disabled",
        description: `${res.specialization_name} updated for ${selectedHospital?.hospital_name}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Adoption update failed",
        description: extractPlatformError(err, "Unable to update hospital specialization."),
      });
    },
  });

  const openCreate = () => {
    createMutation.reset();
    editMutation.reset();
    setEditing(null);
    setSpecName("");
    setModalOpen(true);
  };

  const openEdit = (item: PlatformSpecializationItem) => {
    createMutation.reset();
    editMutation.reset();
    setEditing(item);
    setSpecName(item.specialization_name);
    setModalOpen(true);
  };

  const filteredAdoptionItems = (adoptionQuery.data?.items ?? []).filter((item) => {
    if (search.trim()) {
      const term = search.trim().toLowerCase();
      if (!item.specialization_name.toLowerCase().includes(term)) return false;
    }
    if (activeFilter === "adopted") return item.adopted;
    if (activeFilter === "not_adopted") return !item.adopted;
    if (activeFilter === "active") return item.hospital_is_active;
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-slate-200 bg-white p-0.5 text-xs">
            {selectedHospital && (
              <button
                type="button"
                onClick={() => {
                  setViewMode("hospital");
                  setActiveFilter("");
                }}
                className={`rounded px-3 py-1 font-semibold transition-colors ${
                  effectiveView === "hospital"
                    ? "bg-[#0B1528] text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {selectedHospital.hospital_code} Adoption
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setViewMode("global");
                setActiveFilter("");
                setPage(1);
              }}
              className={`rounded px-3 py-1 font-semibold transition-colors ${
                effectiveView === "global"
                  ? "bg-[#0B1528] text-white"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Global Canonical Catalogue
            </button>
            <button
              type="button"
              onClick={() => {
                setViewMode("local");
                setActiveFilter("");
                setPage(1);
              }}
              className={`rounded px-3 py-1 font-semibold transition-colors ${
                effectiveView === "local"
                  ? "bg-[#0B1528] text-white"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Hospital-Specific Specializations
            </button>
          </div>
          <p className="text-xs text-slate-600">
            {effectiveView === "hospital" && selectedHospital
              ? `Hospital-level adoption for ${selectedHospital.hospital_name} (separate from global master data).`
              : effectiveView === "local"
                ? "Hospital-specific specializations created by individual hospitals (isolated from global catalog)."
                : "Global canonical specialization catalogue shared across MediConnect hospitals."}
          </p>
        </div>

        <button
          type="button"
          onClick={openCreate}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800"
        >
          <AdminIcon name="plus" className="h-3.5 w-3.5" />
          New Canonical Specialization
        </button>
      </div>

      {/* HOSPITAL-LEVEL ADOPTION VIEW */}
      {effectiveView === "hospital" && selectedHospital ? (
        <div className="space-y-4">
          <FilterBar
            searchValue={search}
            onSearchChange={setSearch}
            searchLabel="Search hospital specializations"
            searchPlaceholder="Filter canonical specializations..."
            hasActiveFilters={Boolean(search.trim() || activeFilter)}
            onReset={() => {
              setSearch("");
              setActiveFilter("");
            }}
          >
            <select
              aria-label="Filter adoption status"
              value={activeFilter}
              onChange={(e) => setActiveFilter(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All canonical entries</option>
              <option value="adopted">Adopted by hospital</option>
              <option value="active">Active in hospital</option>
              <option value="not_adopted">Not yet adopted</option>
            </select>
          </FilterBar>

          {adoptionQuery.isLoading ? (
            <TableSkeleton rows={6} cols={5} />
          ) : adoptionQuery.isError ? (
            <ErrorState
              title="Unable to load hospital specializations"
              description={extractPlatformError(
                adoptionQuery.error,
                "Failed to load specialization adoption.",
              )}
              onRetry={() => void adoptionQuery.refetch()}
            />
          ) : filteredAdoptionItems.length === 0 ? (
            <EmptyState
              icon="layers"
              title="No specializations found"
              description="Add canonical specializations to the global catalog first, then adopt them per hospital."
            />
          ) : (
            <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="bg-slate-50/90 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Canonical Specialization</th>
                      <th className="px-4 py-3">Global Catalogue</th>
                      <th className="px-4 py-3">Hospital Adoption</th>
                      <th className="px-4 py-3">Hospital Doctors</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredAdoptionItems.map((item) => (
                      <tr key={item.specialization_id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-medium text-slate-900">
                          {item.specialization_name}
                        </td>
                        <td className="px-4 py-3">
                          <SemanticBadge>
                            {item.global_is_active ? "Active" : "Inactive"}
                          </SemanticBadge>
                        </td>
                        <td className="px-4 py-3">
                          {!item.adopted ? (
                            <SemanticBadge tone="neutral">Not Adopted</SemanticBadge>
                          ) : item.hospital_is_active ? (
                            <SemanticBadge tone="success">Active</SemanticBadge>
                          ) : (
                            <SemanticBadge tone="warning">Disabled</SemanticBadge>
                          )}
                        </td>
                        <td className="px-4 py-3 text-xs tabular-nums text-slate-700">
                          {formatNumber(item.hospital_doctor_count)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-right">
                          <button
                            type="button"
                            disabled={
                              adoptMutation.isPending ||
                              (!item.global_is_active && !item.hospital_is_active)
                            }
                            onClick={() =>
                              adoptMutation.mutate({
                                hospitalId: selectedHospital.hospital_id,
                                specializationId: item.specialization_id,
                                adopted: item.adopted,
                                nextActive: !item.hospital_is_active,
                              })
                            }
                            className={`rounded-md px-2.5 py-1 text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${
                              !item.adopted
                                ? "bg-indigo-50 text-indigo-700 hover:bg-indigo-100"
                                : item.hospital_is_active
                                  ? "text-amber-700 hover:bg-amber-50"
                                  : "text-emerald-700 hover:bg-emerald-50"
                            }`}
                          >
                            {!item.adopted
                              ? "Adopt"
                              : item.hospital_is_active
                                ? "Disable for Hospital"
                                : "Enable for Hospital"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* GLOBAL CANONICAL CATALOGUE VIEW */
        <div className="space-y-4">
          <FilterBar
            searchValue={search}
            onSearchChange={(val) => {
              setSearch(val);
              setPage(1);
            }}
            searchLabel="Search global specializations"
            searchPlaceholder="Search canonical specialization name..."
            hasActiveFilters={Boolean(search.trim() || activeFilter)}
            onReset={() => {
              setSearch("");
              setActiveFilter("");
              setPage(1);
            }}
          >
            <select
              aria-label="Filter global specializations by status"
              value={activeFilter}
              onChange={(e) => {
                setActiveFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All global statuses</option>
              <option value="true">Active</option>
              <option value="false">Disabled</option>
            </select>
          </FilterBar>

          {globalQuery.isLoading ? (
            <TableSkeleton rows={6} cols={5} />
          ) : globalQuery.isError ? (
            <ErrorState
              title="Unable to load canonical catalog"
              description={extractPlatformError(
                globalQuery.error,
                "Failed to load specializations.",
              )}
              onRetry={() => void globalQuery.refetch()}
            />
          ) : !globalQuery.data || globalQuery.data.items.length === 0 ? (
            <EmptyState
              icon="layers"
              title="No canonical specializations"
              description="Create canonical clinical specializations to maintain consistent taxonomy across all hospitals."
              action={
                <button
                  type="button"
                  onClick={openCreate}
                  className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
                >
                  <AdminIcon name="plus" className="h-3.5 w-3.5" />
                  New Canonical Specialization
                </button>
              }
            />
          ) : (
            <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="bg-slate-50/90 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3">
                        {effectiveView === "local"
                          ? "Hospital-Specific Specialization"
                          : "Canonical Specialization"}
                      </th>
                      <th className="px-4 py-3">
                        {effectiveView === "local" ? "Owning Hospital" : "Hospital Adoption"}
                      </th>
                      <th className="px-4 py-3">Doctors</th>
                      <th className="px-4 py-3">Global Status</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {globalQuery.data.items.map((item) => {
                      const hospitalsUsing = item.hospitals ?? [];
                      const isExpanded = expandedSpecId === item.specialization_id;
                      return (
                        <tr key={item.specialization_id} className="hover:bg-slate-50/70">
                          <td className="px-4 py-3">
                            <p className="font-semibold text-slate-900">
                              {item.specialization_name}
                            </p>
                            {isExpanded && hospitalsUsing.length > 0 && (
                              <div className="mt-2 flex flex-wrap gap-1.5">
                                {hospitalsUsing.map((h) => (
                                  <span
                                    key={h.hospital_id}
                                    className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700"
                                  >
                                    <span className="font-medium">{h.hospital_name}</span>
                                    <span className="text-slate-400">
                                      ({h.is_active ? "Active" : "Disabled"})
                                    </span>
                                  </span>
                                ))}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-xs">
                            {effectiveView === "local" ? (
                              <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
                                <span>{item.hospital_name ?? `Hospital #${item.hospital_id ?? "?"}`}</span>
                                {item.hospital_code && (
                                  <span className="font-mono text-[11px] text-slate-500">
                                    ({item.hospital_code})
                                  </span>
                                )}
                              </span>
                            ) : (
                              <button
                                type="button"
                                disabled={hospitalsUsing.length === 0}
                                onClick={() =>
                                  setExpandedSpecId(isExpanded ? null : item.specialization_id)
                                }
                                className="inline-flex items-center gap-1 font-medium tabular-nums text-slate-700 hover:text-indigo-700 disabled:cursor-default disabled:hover:text-slate-700"
                              >
                                <span>
                                  {formatNumber(item.active_hospital_count ?? item.hospital_count)} active
                                  {item.hospital_count > 0
                                    ? ` / ${formatNumber(item.hospital_count)} adopting`
                                    : " hospitals"}
                                </span>
                                {hospitalsUsing.length > 0 && (
                                  <AdminIcon
                                    name="chevronDown"
                                    className={`h-3.5 w-3.5 transition-transform ${
                                      isExpanded ? "rotate-180" : ""
                                    }`}
                                  />
                                )}
                              </button>
                            )}
                          </td>
                          <td className="px-4 py-3 text-xs tabular-nums text-slate-700">
                            {formatNumber(item.doctor_count ?? 0)}
                          </td>
                          <td className="px-4 py-3">
                            <SemanticBadge>{item.is_active ? "Active" : "Inactive"}</SemanticBadge>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right">
                            {effectiveView === "local" ? (
                              <span className="text-xs text-slate-400">Hospital-owned</span>
                            ) : (
                              <div className="inline-flex items-center gap-1">
                                <button
                                  type="button"
                                  onClick={() => openEdit(item)}
                                  className="rounded-md px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                                >
                                  Edit
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    globalToggleMutation.mutate({
                                      id: item.specialization_id,
                                      isActive: !item.is_active,
                                    })
                                  }
                                  className="rounded-md px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                                >
                                  {item.is_active ? "Disable" : "Enable"}
                                </button>
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <PaginationBar
                page={globalQuery.data.page}
                totalPages={globalQuery.data.total_pages}
                total={globalQuery.data.total}
                pageSize={globalQuery.data.page_size}
                onPageChange={setPage}
              />
            </div>
          )}
        </div>
      )}

      {/* Create / Rename Canonical Specialization Modal */}
      <FormModal
        open={modalOpen}
        title={editing ? "Edit Canonical Specialization" : "New Canonical Specialization"}
        description="Canonical specializations are globally unique to prevent duplicate medical taxonomy records."
        errorMessage={
          createMutation.isError || editMutation.isError
            ? extractPlatformError(
                createMutation.error ?? editMutation.error,
                "Unable to save specialization.",
              )
            : null
        }
        onClose={() => {
          setModalOpen(false);
          setEditing(null);
        }}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (editing) {
              editMutation.mutate({ id: editing.specialization_id, name: specName });
            } else {
              createMutation.mutate();
            }
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="canon_spec_name" className="block text-xs font-semibold text-slate-700">
              Specialization Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="canon_spec_name"
              required
              minLength={2}
              maxLength={100}
              value={specName}
              onChange={(e) => setSpecName(e.target.value)}
              placeholder="e.g. Interventional Cardiology"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => {
                setModalOpen(false);
                setEditing(null);
              }}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending || editMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {createMutation.isPending || editMutation.isPending ? "Saving..." : "Save"}
            </button>
          </div>
        </form>
      </FormModal>
    </div>
  );
}
