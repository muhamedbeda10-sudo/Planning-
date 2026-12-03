"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { FileQuestion } from "lucide-react";
import Link from "next/link";
import { PlanView } from "@/components/plan/PlanView";
import { EmptyState } from "@/components/primitives";
import { TableSkeleton } from "@/components/DataTable";

function Inner() {
  const sp = useSearchParams();
  const path = sp.get("path");
  if (!path) {
    return <EmptyState icon={FileQuestion} title="No plan selected" hint="Pick a plan from the plans list." action={<Link href="/plans/" className="btn btn-primary btn-sm">Plans</Link>} />;
  }
  return <PlanView key={path} path={path} initialTab={sp.get("tab") ?? undefined} initialDay={sp.get("day") ?? undefined} />;
}

export default function PlanViewPage() {
  return (
    <div className="page">
      <Suspense fallback={<TableSkeleton />}>
        <Inner />
      </Suspense>
    </div>
  );
}
