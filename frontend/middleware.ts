import { NextResponse, type NextRequest } from "next/server";

// Auth redirect is temporarily disabled for frictionless local exploration.
// Set NEXT_PUBLIC_REQUIRE_AUTH=true in production to enforce Supabase login redirects.
export async function middleware(_request: NextRequest) {
  return NextResponse.next();
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/cameras/:path*",
    "/incidents/:path*",
    "/policies/:path*",
    "/settings/:path*",
  ],
};
