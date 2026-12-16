"use client";

import { type QueryKey, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "@adamago/ui/components/toaster";

/**
 * A status change on a detail page: on success the detail query gets the
 * response, the lists under `listKey` refetch, and `successMessage` shows.
 * Failures toast through AppProviders.
 */
export function useAdminAction<Input, Output>({
  detailKey,
  listKey,
  successMessage,
  action,
}: {
  detailKey: QueryKey;
  listKey: QueryKey;
  successMessage: string;
  action: (input: Input) => Promise<Output>;
}) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: async (output) => {
      client.setQueryData(detailKey, output);
      toast.success(successMessage);
      await client.invalidateQueries({ queryKey: listKey });
    },
  });
}
