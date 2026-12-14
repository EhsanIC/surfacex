import { NextRequest, NextResponse } from "next/server"

const SESSION_COOKIE = "session"

// Portfolio-demo deployments pair this build-time flag with
// PUBLIC_DEMO_MODE=true on the API: the panel is public and needs no
// login. It is inlined at build time, so toggling it requires a redeploy.
// The API remains the real enforcement point either way.
const PUBLIC_DEMO = process.env.NEXT_PUBLIC_PUBLIC_DEMO_MODE === "true"

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl

  if (
    PUBLIC_DEMO ||
    pathname === "/login" ||
    request.cookies.has(SESSION_COOKIE)
  ) {
    return NextResponse.next()
  }

  const loginUrl = request.nextUrl.clone()
  loginUrl.pathname = "/login"
  loginUrl.search = ""
  return NextResponse.redirect(loginUrl)
}

export const config = {
  matcher: [
    "/((?!api/backend|_next/static|_next/image|favicon.ico|.*\\..*).*)",
  ],
}
