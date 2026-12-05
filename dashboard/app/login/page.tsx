import { LoginForm } from "@/components/organisms/login-form"
import { AuthShell } from "@/components/templates/auth-shell"

export default function LoginPage() {
  return (
    <AuthShell>
      <LoginForm />
    </AuthShell>
  )
}
