import { Reset } from "./reset";

export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const { token } = await searchParams;
  return <Reset token={typeof token === "string" ? token : ""} />;
}
