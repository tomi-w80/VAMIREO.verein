import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { Option, Permission, Role } from "./types";

export const useRoles = (enabled = true) =>
  useQuery({ queryKey: ["roles"], queryFn: () => api.get<Role[]>("/admin/roles"), enabled });
export const usePermissions = () =>
  useQuery({ queryKey: ["permissions"], queryFn: () => api.get<Permission[]>("/admin/permissions") });
export const useUserOptions = () =>
  useQuery({ queryKey: ["user-options"], queryFn: () => api.get<Option[]>("/admin/user-options") });

/** Mutation mit anschließender Aktualisierung der angegebenen Abfragen. */
export function useAction<TArgs, TResult = unknown>(
  fn: (a: TArgs) => Promise<TResult>,
  invalidate: string[][],
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => invalidate.forEach((k) => qc.invalidateQueries({ queryKey: k })),
  });
}
