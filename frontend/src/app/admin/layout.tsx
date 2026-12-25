"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Waiting } from "@/components/ui";
import { useSession } from "@/lib/session";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const { ready, me, can } = useSession();
  const path = usePathname();
  if (!ready) return <div className="wrap"><Waiting /></div>;
  if (!me || !can("event_admin", "challenge_author", "moderator")) return <div className="narrow page stack"><h1>For organisers</h1><p>{me ? "Your account is not allowed to organise events. An administrator can give you a role." : "Sign in with an organiser account to continue."}</p>{!me && <p><Link href={`/login?next=${encodeURIComponent(path)}`}>Sign in</Link></p>}</div>;
  const links: [string, string, boolean][] = [["/admin", "Overview", can("event_admin", "moderator")], ["/admin/events", "Events", can("event_admin", "challenge_author")], ["/admin/submissions", "Submissions", can("event_admin", "moderator")],
    ["/admin/users", "People", can("super_admin")], ["/admin/audit-logs", "History", can("super_admin")], ["/admin/settings", "Settings", can("super_admin")]];
  return (
    <div className="wrap page shell">
      <nav className="side" aria-label="Organise">{links.filter((l) => l[2]).map(([href, text]) => <Link key={href} href={href} aria-current={(href === "/admin" ? path === href : path.startsWith(href)) ? "page" : undefined}>{text}</Link>)}</nav>
      <div className="stack loose">{children}</div>
    </div>
  );
}
