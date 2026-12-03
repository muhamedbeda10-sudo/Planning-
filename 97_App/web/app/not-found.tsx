"use client";

import Link from "next/link";
import { Compass } from "lucide-react";
import { EmptyState } from "@/components/primitives";

export default function NotFound() {
  return (
    <div className="page">
      <div className="card">
        <EmptyState icon={Compass} title="Page not found" hint="The link may be old or mistyped." action={<Link href="/" className="btn btn-primary btn-sm">Back to Home</Link>} />
      </div>
    </div>
  );
}
