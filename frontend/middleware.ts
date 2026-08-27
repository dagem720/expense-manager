import { NextRequest, NextResponse } from "next/server";

const PROTECTED_PREFIXES = ["/dashboard", "/expenses", "/settings"];
const AUTH_PAGES = ["/login", "/register"];

/**
 * Fast, non-authoritative route gate: redirects based on cookie presence
 * alone, with no round trip to the API. Real authorization always happens
 * server-side in Django on every request — this only avoids flashing a
 * protected page at a signed-out visitor (or vice versa).
 */
export function middleware(request: NextRequest) {
  const hasSession = request.cookies.has("access_token");
  const { pathname } = request.nextUrl;

  if (PROTECTED_PREFIXES.some((p) => pathname.startsWith(p)) && !hasSession) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", pathname);
    return NextResponse.redirect(loginUrl);
  }

  if (AUTH_PAGES.includes(pathname) && hasSession) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/dashboard/:path*", "/expenses/:path*", "/settings/:path*", "/login", "/register"],
};
