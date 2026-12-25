import { NextResponse, type NextRequest } from "next/server";

/** Sends signed-out visitors to the sign-in page. The API makes the real decision on every request. */
export function proxy(request: NextRequest) {
  if (request.cookies.has("signed_in")) return NextResponse.next();
  const to = request.nextUrl.clone();
  to.pathname = "/login";
  to.search = "";
  to.searchParams.set("next", request.nextUrl.pathname + request.nextUrl.search);
  return NextResponse.redirect(to);
}

export const config = { matcher: ["/dashboard/:path*", "/profile/:path*", "/admin/:path*", "/teams/:path*"] };
