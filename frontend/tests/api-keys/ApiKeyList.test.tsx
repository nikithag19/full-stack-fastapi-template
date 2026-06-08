import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactElement } from "react"
import { beforeEach, describe, expect, test, vi } from "vitest"

import type { ApiKeyPublic } from "@/client"
import { ApiKeysService } from "@/client"
import ApiKeyList, {
  keyStatus,
  maskPrefix,
} from "@/components/api-keys/ApiKeyList"

vi.mock("@/hooks/useCustomToast", () => ({
  default: () => ({
    showSuccessToast: vi.fn(),
    showErrorToast: vi.fn(),
  }),
}))

function makeKey(overrides: Partial<ApiKeyPublic> = {}): ApiKeyPublic {
  return {
    id: "22222222-2222-2222-2222-222222222222",
    name: "CI key",
    scopes: ["items:read", "items:write"],
    rate_limit_per_min: 300,
    key_prefix: "AbCdEfGhIjKl",
    created_at: "2026-06-01T00:00:00Z",
    expires_at: null,
    revoked_at: null,
    last_used_at: null,
    ...overrides,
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

beforeEach(() => {
  vi.restoreAllMocks()
})

describe("ApiKeyList", () => {
  test("renders rows with masked prefix, never the full prefix", () => {
    renderWithClient(<ApiKeyList keys={[makeKey()]} />)

    expect(screen.getByText("CI key")).toBeInTheDocument()
    // Mask shows only the first 4 chars of the 12-char prefix
    expect(screen.getByText(/fsfa_…_AbCd…/)).toBeInTheDocument()
    expect(document.body.textContent).not.toContain("AbCdEfGhIjKl")
  })

  test("shows scope badges, rate limit and never-used placeholder", () => {
    renderWithClient(<ApiKeyList keys={[makeKey()]} />)

    expect(screen.getByText("items:read")).toBeInTheDocument()
    expect(screen.getByText("items:write")).toBeInTheDocument()
    expect(screen.getByText("300/min")).toBeInTheDocument()
    expect(screen.getByText("Never used")).toBeInTheDocument()
  })

  test("revoked keys are badged, dimmed, and lose the revoke button", () => {
    const revoked = makeKey({
      id: "33333333-3333-3333-3333-333333333333",
      name: "Old key",
      revoked_at: "2026-06-05T00:00:00Z",
    })
    renderWithClient(<ApiKeyList keys={[revoked]} />)

    expect(screen.getByText("Revoked")).toBeInTheDocument()
    expect(screen.getByTestId(`api-key-row-${revoked.id}`).className).toContain(
      "opacity-50",
    )
    expect(
      screen.queryByRole("button", { name: "Revoke" }),
    ).not.toBeInTheDocument()
  })

  test("revoke requires confirmation, then calls the user endpoint", async () => {
    const user = userEvent.setup()
    const revokeSpy = vi
      .spyOn(ApiKeysService, "revokeApiKey")
      .mockResolvedValue(
        makeKey({ revoked_at: "2026-06-08T00:00:00Z" }) as never,
      )
    const adminSpy = vi.spyOn(ApiKeysService, "adminRevokeApiKey")
    const key = makeKey()
    renderWithClient(<ApiKeyList keys={[key]} />)

    await user.click(screen.getByRole("button", { name: "Revoke" }))
    // The confirm dialog is shown; nothing has been revoked yet
    expect(
      await screen.findByText(/This will immediately stop all requests/),
    ).toBeInTheDocument()
    expect(revokeSpy).not.toHaveBeenCalled()

    // Confirm
    const dialog = screen.getByRole("dialog")
    const confirm = Array.from(dialog.querySelectorAll("button")).find(
      (b) => b.textContent === "Revoke",
    )
    expect(confirm).toBeDefined()
    await user.click(confirm as HTMLButtonElement)

    expect(revokeSpy).toHaveBeenCalledWith({ id: key.id })
    expect(adminSpy).not.toHaveBeenCalled()
  })
})

describe("helpers", () => {
  test("keyStatus distinguishes active, revoked, expired", () => {
    expect(keyStatus(makeKey())).toBe("active")
    expect(keyStatus(makeKey({ revoked_at: "2026-06-05T00:00:00Z" }))).toBe(
      "revoked",
    )
    expect(keyStatus(makeKey({ expires_at: "2020-01-01T00:00:00Z" }))).toBe(
      "expired",
    )
    // Revoked wins over expired
    expect(
      keyStatus(
        makeKey({
          revoked_at: "2026-06-05T00:00:00Z",
          expires_at: "2020-01-01T00:00:00Z",
        }),
      ),
    ).toBe("revoked")
  })

  test("maskPrefix truncates to 4 chars with an ellipsis", () => {
    expect(maskPrefix("AbCdEfGhIjKl")).toBe("AbCd…")
  })
})
