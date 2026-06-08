import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ApiKeysService } from "@/client"
import { AdminApiKeyTable } from "@/components/api-keys/AdminApiKeyTable"
import { renderWithClient } from "./renderWithClient"

vi.mock("@/client", () => ({
  ApiKeysService: {
    adminReadApiKeys: vi.fn(),
    adminRevokeApiKey: vi.fn(),
    revokeApiKey: vi.fn(),
  },
}))

function row(overrides: Record<string, unknown> = {}) {
  return {
    id: "1",
    name: "Key",
    scopes: ["items:read"],
    rate_limit_per_min: 60,
    key_prefix: "abc123def456",
    created_at: new Date().toISOString(),
    expires_at: null,
    revoked_at: null,
    last_used_at: null,
    owner_id: "u1",
    user_email: "alice@example.com",
    ...overrides,
  }
}

describe("AdminApiKeyTable", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(ApiKeysService.adminReadApiKeys).mockResolvedValue({
      data: [row()],
      count: 1,
    })
  })

  it("loads and shows the owner email", async () => {
    renderWithClient(<AdminApiKeyTable />)
    expect(await screen.findByText("alice@example.com")).toBeInTheDocument()
  })

  it("filters by user_email substring", async () => {
    const user = userEvent.setup()
    renderWithClient(<AdminApiKeyTable />)
    await screen.findByText("alice@example.com")

    await user.type(screen.getByLabelText(/user email/i), "bob")

    await waitFor(() => {
      const calls = vi.mocked(ApiKeysService.adminReadApiKeys).mock.calls
      const lastCall = calls[calls.length - 1]?.[0]
      expect(lastCall?.userEmail).toBe("bob")
    })
  })

  it("revokes via the admin endpoint, not the user one", async () => {
    vi.mocked(ApiKeysService.adminRevokeApiKey).mockResolvedValue({
      message: "API key revoked",
    })
    const user = userEvent.setup()
    renderWithClient(<AdminApiKeyTable />)
    await screen.findByText("alice@example.com")

    await user.click(screen.getByRole("button", { name: /revoke key/i }))
    await user.click(screen.getByRole("button", { name: /^revoke$/i }))

    await waitFor(() =>
      expect(ApiKeysService.adminRevokeApiKey).toHaveBeenCalledWith({
        apiKeyId: "1",
      }),
    )
    expect(ApiKeysService.revokeApiKey).not.toHaveBeenCalled()
  })
})
