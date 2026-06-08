import { screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ApiKeysService } from "@/client"
import { CreateApiKeyDialog } from "@/components/api-keys/CreateApiKeyDialog"
import { renderWithClient } from "./renderWithClient"

vi.mock("@/client", () => ({
  ApiKeysService: {
    createApiKey: vi.fn(),
  },
}))

const RAW_KEY = "fsfa_test_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"

function makeCreated() {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    name: "My key",
    scopes: ["items:read"],
    rate_limit_per_min: 60,
    key_prefix: "abc123def456",
    created_at: new Date().toISOString(),
    expires_at: null,
    revoked_at: null,
    last_used_at: null,
    key: RAW_KEY,
  }
}

async function openDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: /create new key/i }))
}

describe("CreateApiKeyDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it("rejects an empty name", async () => {
    const user = userEvent.setup()
    renderWithClient(<CreateApiKeyDialog />)
    await openDialog(user)

    // Check a scope so only the name is invalid, then submit.
    await user.click(screen.getByLabelText("items:read"))
    await user.click(screen.getByRole("button", { name: /create key/i }))

    expect(await screen.findByText(/name is required/i)).toBeInTheDocument()
    expect(ApiKeysService.createApiKey).not.toHaveBeenCalled()
  })

  it("requires at least one scope", async () => {
    const user = userEvent.setup()
    renderWithClient(<CreateApiKeyDialog />)
    await openDialog(user)

    await user.type(screen.getByLabelText(/name/i), "My key")
    await user.click(screen.getByRole("button", { name: /create key/i }))

    expect(
      await screen.findByText(/select at least one scope/i),
    ).toBeInTheDocument()
    expect(ApiKeysService.createApiKey).not.toHaveBeenCalled()
  })

  it("shows the raw key once on success", async () => {
    vi.mocked(ApiKeysService.createApiKey).mockResolvedValue(makeCreated())
    const user = userEvent.setup()
    renderWithClient(<CreateApiKeyDialog />)
    await openDialog(user)

    await user.type(screen.getByLabelText(/name/i), "My key")
    await user.click(screen.getByLabelText("items:read"))
    await user.click(screen.getByRole("button", { name: /create key/i }))

    expect(await screen.findByText(RAW_KEY)).toBeInTheDocument()
    expect(ApiKeysService.createApiKey).toHaveBeenCalledTimes(1)
  })

  it("copies the raw key to the clipboard", async () => {
    vi.mocked(ApiKeysService.createApiKey).mockResolvedValue(makeCreated())
    // userEvent.setup() installs its own clipboard stub; override it afterwards
    // so our spy is the one the component calls.
    const user = userEvent.setup()
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    })
    renderWithClient(<CreateApiKeyDialog />)
    await openDialog(user)

    await user.type(screen.getByLabelText(/name/i), "My key")
    await user.click(screen.getByLabelText("items:read"))
    await user.click(screen.getByRole("button", { name: /create key/i }))
    await screen.findByText(RAW_KEY)

    await user.click(screen.getByRole("button", { name: /copy api key/i }))
    expect(writeText).toHaveBeenCalledWith(RAW_KEY)
  })

  it("forgets the raw key after the modal is dismissed", async () => {
    vi.mocked(ApiKeysService.createApiKey).mockResolvedValue(makeCreated())
    const user = userEvent.setup()
    renderWithClient(<CreateApiKeyDialog />)
    await openDialog(user)

    await user.type(screen.getByLabelText(/name/i), "My key")
    await user.click(screen.getByLabelText("items:read"))
    await user.click(screen.getByRole("button", { name: /create key/i }))
    await screen.findByText(RAW_KEY)

    // Dismiss via the confirmation button.
    await user.click(screen.getByRole("button", { name: /i've saved it/i }))

    await waitFor(() => {
      expect(screen.queryByText(RAW_KEY)).not.toBeInTheDocument()
    })

    // Re-opening the dialog must not re-reveal the secret.
    await openDialog(user)
    const dialog = screen.getByRole("dialog")
    expect(within(dialog).queryByText(RAW_KEY)).not.toBeInTheDocument()
  })
})
