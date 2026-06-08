import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactElement } from "react"
import { beforeEach, describe, expect, test, vi } from "vitest"

import type { ApiKeyAdminPublic, ApiKeysAdminPublic } from "@/client"
import { ApiKeysService } from "@/client"
import AdminApiKeyTable from "@/components/api-keys/AdminApiKeyTable"

vi.mock("@/hooks/useCustomToast", () => ({
  default: () => ({
    showSuccessToast: vi.fn(),
    showErrorToast: vi.fn(),
  }),
}))

function makeAdminKey(
  overrides: Partial<ApiKeyAdminPublic> = {},
): ApiKeyAdminPublic {
  return {
    id: "44444444-4444-4444-4444-444444444444",
    user_id: "55555555-5555-5555-5555-555555555555",
    user_email: "alice@example.com",
    name: "alice key",
    scopes: ["items:read"],
    rate_limit_per_min: 60,
    key_prefix: "ZyXwVuTsRqPo",
    created_at: "2026-06-01T00:00:00Z",
    expires_at: null,
    revoked_at: null,
    last_used_at: null,
    ...overrides,
  }
}

function page(data: ApiKeyAdminPublic[]): ApiKeysAdminPublic {
  return { data, count: data.length }
}

function renderWithClient(ui: ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
})

describe("AdminApiKeyTable", () => {
  test("lists keys with the owning user's email", async () => {
    vi.spyOn(ApiKeysService, "adminReadApiKeys").mockResolvedValue(
      page([makeAdminKey()]) as never,
    )
    renderWithClient(<AdminApiKeyTable />)

    expect(await screen.findByText("alice@example.com")).toBeInTheDocument()
    expect(screen.getByText("alice key")).toBeInTheDocument()
  })

  test("filters by user_email substring via the API", async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(ApiKeysService, "adminReadApiKeys")
      .mockResolvedValue(page([makeAdminKey()]) as never)
    renderWithClient(<AdminApiKeyTable />)
    await screen.findByText("alice@example.com")

    await user.type(screen.getByLabelText("User email"), "alice")

    await waitFor(() => {
      expect(spy).toHaveBeenLastCalledWith(
        expect.objectContaining({ userEmail: "alice" }),
      )
    })
  })

  test("revoke calls the ADMIN endpoint, not the user endpoint", async () => {
    const user = userEvent.setup()
    const key = makeAdminKey()
    vi.spyOn(ApiKeysService, "adminReadApiKeys").mockResolvedValue(
      page([key]) as never,
    )
    const adminRevoke = vi
      .spyOn(ApiKeysService, "adminRevokeApiKey")
      .mockResolvedValue({
        ...key,
        revoked_at: "2026-06-08T00:00:00Z",
      } as never)
    const userRevoke = vi.spyOn(ApiKeysService, "revokeApiKey")
    renderWithClient(<AdminApiKeyTable />)
    await screen.findByText("alice@example.com")

    await user.click(screen.getByRole("button", { name: "Revoke" }))
    const dialog = await screen.findByRole("dialog")
    const confirm = Array.from(dialog.querySelectorAll("button")).find(
      (b) => b.textContent === "Revoke",
    )
    await user.click(confirm as HTMLButtonElement)

    expect(adminRevoke).toHaveBeenCalledWith({ id: key.id })
    expect(userRevoke).not.toHaveBeenCalled()
  })

  test("shows the empty state when no keys match", async () => {
    vi.spyOn(ApiKeysService, "adminReadApiKeys").mockResolvedValue(
      page([]) as never,
    )
    renderWithClient(<AdminApiKeyTable />)

    expect(await screen.findByText("No API keys found.")).toBeInTheDocument()
  })
})
