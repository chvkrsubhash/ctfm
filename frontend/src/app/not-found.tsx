import Link from "next/link";
export default function NotFound() {
  return <div className="narrow page stack"><h1>No flag here</h1><p>This page does not exist, or it has moved.</p><p><Link href="/events">See the events</Link></p></div>;
}
