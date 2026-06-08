import { screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ApiKeysService } from "@/client"
import { ApiKeyList } from "@/components/api-keys/ApiKeyList"
import { renderWithClient } from "./renderWithClient"

vi.mock("@/client", () => ({
  ApiKeysService: {
    readApiKeys: vi.fn(),
  },
}))

describe("ApiKeyList", () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it("renders the empty state when there are no keys", async () => {
    vi.mocked(ApiKeysService.readApiKeys).mockResolvedValue({
      data: [],
      count: 0,
    })
    renderWithClient(<ApiKeyList />)
    expect(await screen.findByText(/no api keys yet/i)).toBeInTheDocument()
  })

  it("renders rows with the masked prefix", async () => {
    vi.mocked(ApiKeysService.readApiKeys).mockResolvedValue({
      data: [
        {
          id: "1",
          name: "Prod key",
          scopes: ["items:read"],
          rate_limit_per_min: 300,
          key_prefix: "abc123def456",
          created_at: new Date().toISOString(),
          expires_at: null,
          revoked_at: null,
          last_used_at: null,
        },
      ],
      count: 1,
    })
    renderWithClient(<ApiKeyList />)

    expect(await screen.findByText("Prod key")).toBeInTheDocument()
    expect(screen.getByText("fsfa_…_abc123def456")).toBeInTheDocument()
    expect(screen.getByText("Never used")).toBeInTheDocument()
  })

  it("dims revoked rows and hides their revoke action", async () => {
    vi.mocked(ApiKeysService.readApiKeys).mockResolvedValue({
      data: [
        {
          id: "1",
          name: "Old key",
          scopes: ["items:read"],
          rate_limit_per_min: 60,
          key_prefix: "zzz000zzz000",
          created_at: new Date().toISOString(),
          expires_at: null,
          revoked_at: new Date().toISOString(),
          last_used_at: null,
        },
      ],
      count: 1,
    })
    renderWithClient(<ApiKeyList />)

    expect(await screen.findByText("Revoked")).toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: /revoke old key/i }),
    ).not.toBeInTheDocument()
  })
})
