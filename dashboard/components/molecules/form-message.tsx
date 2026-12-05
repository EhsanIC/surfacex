import { AlertCircleIcon, CheckCircle2Icon } from "lucide-react"

import { Alert, AlertDescription } from "@/components/atoms/alert"

type FormMessageProps = {
  message: string | null
  variant?: "destructive" | "success"
}

export function FormMessage({
  message,
  variant = "destructive",
}: FormMessageProps) {
  if (!message) {
    return null
  }

  return (
    <Alert variant={variant}>
      {variant === "success" ? (
        <CheckCircle2Icon />
      ) : (
        <AlertCircleIcon />
      )}
      <AlertDescription className={variant === "destructive" ? "text-current" : undefined}>
        {message}
      </AlertDescription>
    </Alert>
  )
}
