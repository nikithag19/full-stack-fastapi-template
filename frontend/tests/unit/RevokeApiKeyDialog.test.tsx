import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ApiKeysService } from "@/client"
import { RevokeApiKeyDialog } from "@/components/api-keys/RevokeApiKeyDialog"
import { renderWithClient } from "./renderWithClient"

vi.mock("@/client", () => ({
  ApiKeysService: {
    revokeApiKey: vi.fn(),
    adminRevokeApiKey: vi.fn(),
  },
}))

describe("RevokeApiKeyDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it("requires confirmation before calling the API", async () => {
    vi.mocked(ApiKeysService.revokeApiKey).mockResolvedValue({
      message: "API key revoked",
    })
    const user = userEvent.setup()
    renderWithClient(<RevokeApiKeyDialog apiKeyId="abc" apiKeyName="Prod" />)

    // Opening the dialog alone must not revoke.
    await user.click(screen.getByRole("button", { name: /revoke prod/i }))
    expect(ApiKeysService.revokeApiKey).not.toHaveBeenCalled()

    // Confirm triggers the call.
    await user.click(screen.getByRole("button", { name: /^revoke$/i }))
    await waitFor(() =>
      expect(ApiKeysService.revokeApiKey).toHaveBeenCalledWith({
        apiKeyId: "abc",
      }),
    )
  })

  it("calls the admin endpoint for the admin variant", async () => {
    vi.mocked(ApiKeysService.adminRevokeApiKey).mockResolvedValue({
      message: "API key revoked",
    })
    const user = userEvent.setup()
    renderWithClient(
      <RevokeApiKeyDialog apiKeyId="xyz" apiKeyName="Other" variant="admin" />,
    )

    await user.click(screen.getByRole("button", { name: /revoke other/i }))
    await user.click(screen.getByRole("button", { name: /^revoke$/i }))

    await waitFor(() =>
      expect(ApiKeysService.adminRevokeApiKey).toHaveBeenCalledWith({
        apiKeyId: "xyz",
      }),
    )
    expect(ApiKeysService.revokeApiKey).not.toHaveBeenCalled()
  })
})
