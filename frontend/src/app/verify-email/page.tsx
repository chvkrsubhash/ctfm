import { Verify } from "./verify";

export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const { token } = await searchParams;
  return <Verify token={typeof token === "string" ? token : ""} />;
}
