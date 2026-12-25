"use client";
export default function PageError({ reset }: { error: Error; reset: () => void }) {
  return <div className="narrow page stack"><h1>This page stopped working</h1><p>Your points and account are safe. Load it again to continue.</p><div><button className="btn" onClick={reset}>Load it again</button></div></div>;
}
