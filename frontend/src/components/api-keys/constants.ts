// Shared option lists + formatting helpers for the API key UI. Kept in one
// place so the create dialog, list, and admin table stay consistent.

export const AVAILABLE_SCOPES = [
  { value: "items:read", label: "items:read" },
  { value: "items:write", label: "items:write" },
  { value: "users:read", label: "users:read" },
] as const

export const RATE_LIMIT_OPTIONS = [
  { value: "60", label: "60 / min" },
  { value: "300", label: "300 / min" },
  { value: "1000", label: "1000 / min" },
] as const

export const EXPIRY_OPTIONS = [
  { value: "never", label: "Never", days: null },
  { value: "30", label: "30 days", days: 30 },
  { value: "90", label: "90 days", days: 90 },
  { value: "365", label: "1 year", days: 365 },
] as const

export type ApiKeyStatus = "active" | "revoked" | "expired"

export function getKeyStatus(key: {
  revoked_at?: string | null
  expires_at?: string | null
}): ApiKeyStatus {
  if (key.revoked_at) {
    return "revoked"
  }
  if (key.expires_at && new Date(key.expires_at) <= new Date()) {
    return "expired"
  }
  return "active"
}

export function maskedPrefix(prefix: string): string {
  // Show the human-identifiable prefix, truncated with an ellipsis.
  return `fsfa_…_${prefix}`
}

export function formatDate(value?: string | null): string {
  if (!value) {
    return "Never"
  }
  return new Date(value).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  })
}

export function formatLastUsed(value?: string | null): string {
  if (!value) {
    return "Never used"
  }
  return new Date(value).toLocaleString()
}
