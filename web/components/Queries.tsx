"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Suspense, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { onAuthChange } from "@/lib/auth";

const client = new QueryClient({
  defaultOptions: { queries: { retry: (n, e) => n < 2 && e instanceof ApiError && e.code === "OFFLINE", staleTime: 30_000 } },
});
onAuthChange(() => client.clear()); // máy dùng chung: người sau không thấy dữ liệu của người trước

/** Chỉ bọc trang có đọc dữ liệu qua React Query, để /learn không phải tải thư viện này. */
export function Queries({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={client}>
      <Suspense>{children}</Suspense>
    </QueryClientProvider>
  );
}
