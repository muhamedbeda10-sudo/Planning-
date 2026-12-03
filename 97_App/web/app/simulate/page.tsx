"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { BASE } from "@/lib/api";

// What-if is a step of New plan now (Beda 03-12: one workflow, no duplicate screens). Old links land there.
export default function Simulate() {
  const router = useRouter();
  useEffect(() => { router.replace("/new/#what-if"); }, [router]);
  return <p className="text-sm text-muted p-4">What-if moved into <a className="underline" href={`${BASE}/new/`}>New plan</a> (step 5)…</p>;
}
