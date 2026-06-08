import { describe, expect, it } from "vitest"

import {
  formatDate,
  formatLastUsed,
  getKeyStatus,
  maskedPrefix,
} from "@/components/api-keys/constants"

describe("getKeyStatus", () => {
  it("returns revoked when revoked_at is set", () => {
    expect(
      getKeyStatus({ revoked_at: "2020-01-01T00:00:00Z", expires_at: null }),
    ).toBe("revoked")
  })

  it("returns expired when past expiry and not revoked", () => {
    expect(
      getKeyStatus({ revoked_at: null, expires_at: "2000-01-01T00:00:00Z" }),
    ).toBe("expired")
  })

  it("returns active when not revoked and not expired", () => {
    expect(
      getKeyStatus({ revoked_at: null, expires_at: "2999-01-01T00:00:00Z" }),
    ).toBe("active")
  })

  it("treats a null expiry as never-expiring", () => {
    expect(getKeyStatus({ revoked_at: null, expires_at: null })).toBe("active")
  })
})

describe("formatting helpers", () => {
  it("masks the prefix for display", () => {
    expect(maskedPrefix("abc123def456")).toBe("fsfa_…_abc123def456")
  })

  it("formats a missing date as Never", () => {
    expect(formatDate(null)).toBe("Never")
  })

  it("formats a missing last-used as Never used", () => {
    expect(formatLastUsed(null)).toBe("Never used")
  })
})
