"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { BASE } from "@/lib/api";

// Plans is the home page now (Beda 03-12: one place per function, no duplicate screens). Old links land there;
// a plan itself stays at /plans/view/.
export default function PlansMoved() {
  const router = useRouter();
  useEffect(() => { router.replace("/"); }, [router]);
  return <p className="text-sm text-muted p-4">Plans moved to the <a className="underline" href={`${BASE}/`}>home page</a>…</p>;
}
