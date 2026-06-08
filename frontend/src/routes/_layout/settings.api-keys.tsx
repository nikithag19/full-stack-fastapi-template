import { createFileRoute } from "@tanstack/react-router"

import { ApiKeyList } from "@/components/api-keys/ApiKeyList"

export const Route = createFileRoute("/_layout/settings/api-keys")({
  component: ApiKeysSettings,
  head: () => ({
    meta: [
      {
        title: "API Keys - FastAPI Template",
      },
    ],
  }),
})

function ApiKeysSettings() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">API Keys</h1>
        <p className="text-muted-foreground">
          Create scoped, rate-limited keys for programmatic access to the API.
        </p>
      </div>
      <ApiKeyList />
    </div>
  )
}
