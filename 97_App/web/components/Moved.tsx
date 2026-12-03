"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { BASE } from "@/lib/api";

/** A screen merged into another (Beda 03-12: one place per function, no duplicate screens): old links land there. */
export function Moved({ to, what, where }: { to: string; what: string; where: string }) {
  const router = useRouter();
  useEffect(() => { router.replace(to); }, [router, to]);
  return <p className="text-sm text-muted p-4">{what} moved to <a className="underline" href={`${BASE}${to.split("#")[0]}`}>{where}</a>…</p>;
}
