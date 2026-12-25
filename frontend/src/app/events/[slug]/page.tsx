import { Suspense } from "react";
import { EventView } from "@/components/event/view";
import { Waiting } from "@/components/ui";

export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <Suspense fallback={<div className="wrap"><Waiting /></div>}><EventView slug={slug} /></Suspense>;
}
