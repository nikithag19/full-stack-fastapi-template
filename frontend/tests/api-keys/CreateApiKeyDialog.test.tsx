import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactElement } from "react"
import { beforeEach, describe, expect, test, vi } from "vitest"

import type { ApiKeyWithSecret } from "@/client"
import { ApiKeysService } from "@/client"
import CreateApiKeyDialog from "@/components/api-keys/CreateApiKeyDialog"

vi.mock("@/hooks/useCustomToast", () => ({
  default: () => ({
    showSuccessToast: vi.fn(),
    showErrorToast: vi.fn(),
  }),
}))

const RAW_KEY = "fsfa_test_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-A"

function createdKey(): ApiKeyWithSecret {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    name: "Production webhook",
    scopes: ["items:read"],
    rate_limit_per_min: 60,
    key_prefix: "AbCdEfGhIjKl",
    created_at: "2026-06-08T00:00:00Z",
    expires_at: null,
    revoked_at: null,
    last_used_at: null,
    key: RAW_KEY,
  }
}

function renderWithClient(ui: ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
  )
}

async function openDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByTestId("create-api-key-button"))
}

async function fillValidForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(
    screen.getByPlaceholderText("e.g. Production webhook"),
    "Production webhook",
  )
  await user.click(screen.getByLabelText(/items:read — read items/))
}

beforeEach(() => {
  vi.restoreAllMocks()
})

describe("CreateApiKeyDialog", () => {
  test("rejects an empty name", async () => {
    const user = userEvent.setup()
    const spy = vi.spyOn(ApiKeysService, "createApiKey")
    renderWithClient(<CreateApiKeyDialog />)

    await openDialog(user)
    // check a scope but leave the name empty
    await user.click(screen.getByLabelText(/items:read — read items/))
    await user.click(screen.getByRole("button", { name: "Create key" }))

    expect(await screen.findByText("Name is required")).toBeInTheDocument()
    expect(spy).not.toHaveBeenCalled()
  })

  test("requires at least one scope", async () => {
    const user = userEvent.setup()
    const spy = vi.spyOn(ApiKeysService, "createApiKey")
    renderWithClient(<CreateApiKeyDialog />)

    await openDialog(user)
    await user.type(
      screen.getByPlaceholderText("e.g. Production webhook"),
      "My key",
    )
    await user.click(screen.getByRole("button", { name: "Create key" }))

    expect(
      await screen.findByText("Select at least one scope"),
    ).toBeInTheDocument()
    expect(spy).not.toHaveBeenCalled()
  })

  test("renders the one-time key modal on success", async () => {
    const user = userEvent.setup()
    vi.spyOn(ApiKeysService, "createApiKey").mockResolvedValue(
      createdKey() as never,
    )
    renderWithClient(<CreateApiKeyDialog />)

    await openDialog(user)
    await fillValidForm(user)
    await user.click(screen.getByRole("button", { name: "Create key" }))

    expect(await screen.findByTestId("raw-api-key")).toHaveTextContent(RAW_KEY)
    expect(screen.getByText("Save your API key")).toBeInTheDocument()
    // The surrounding Radix dialog is labelled
    expect(screen.getByRole("dialog")).toBeInTheDocument()
  })

  test("copy button writes the raw key to the clipboard", async () => {
    const user = userEvent.setup()
    vi.spyOn(ApiKeysService, "createApiKey").mockResolvedValue(
      createdKey() as never,
    )
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(window, "isSecureContext", {
      value: true,
      configurable: true,
    })
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    })
    renderWithClient(<CreateApiKeyDialog />)

    await openDialog(user)
    await fillValidForm(user)
    await user.click(screen.getByRole("button", { name: "Create key" }))
    await screen.findByTestId("raw-api-key")
    await user.click(screen.getByRole("button", { name: "Copy API key" }))

    expect(writeText).toHaveBeenCalledWith(RAW_KEY)
  })

  test("raw key is removed from the DOM after dismissal", async () => {
    const user = userEvent.setup()
    vi.spyOn(ApiKeysService, "createApiKey").mockResolvedValue(
      createdKey() as never,
    )
    renderWithClient(<CreateApiKeyDialog />)

    await openDialog(user)
    await fillValidForm(user)
    await user.click(screen.getByRole("button", { name: "Create key" }))
    await screen.findByTestId("raw-api-key")

    await user.click(screen.getByRole("button", { name: "I've saved it" }))

    await waitFor(() => {
      expect(screen.queryByTestId("raw-api-key")).not.toBeInTheDocument()
    })
    expect(document.body.textContent).not.toContain(RAW_KEY)

    // Re-opening shows the create form, not the key
    await openDialog(user)
    expect(screen.queryByTestId("raw-api-key")).not.toBeInTheDocument()
    expect(document.body.textContent).not.toContain(RAW_KEY)
  })
})
