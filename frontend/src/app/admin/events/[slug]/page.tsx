import { Suspense } from "react";
import { ManageEvent } from "@/components/admin/event";
import { Waiting } from "@/components/ui";

export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <Suspense fallback={<Waiting />}><ManageEvent slug={slug} /></Suspense>;
}
