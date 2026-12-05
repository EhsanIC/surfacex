import { NextRequest, NextResponse } from "next/server"

const SESSION_COOKIE = "session"

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl

  if (pathname === "/login" || request.cookies.has(SESSION_COOKIE)) {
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
