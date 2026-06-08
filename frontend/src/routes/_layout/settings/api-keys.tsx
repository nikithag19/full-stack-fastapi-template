import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { KeyRound } from "lucide-react"
import { Suspense } from "react"

import { ApiKeysService } from "@/client"
import ApiKeyList from "@/components/api-keys/ApiKeyList"
import CreateApiKeyDialog from "@/components/api-keys/CreateApiKeyDialog"
import { Skeleton } from "@/components/ui/skeleton"

function getApiKeysQueryOptions() {
  return {
    queryFn: () => ApiKeysService.readApiKeys(),
    queryKey: ["api-keys"],
  }
}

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

function ApiKeysContent() {
  const { data: apiKeys } = useSuspenseQuery(getApiKeysQueryOptions())

  if (apiKeys.data.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center text-center py-12">
        <div className="rounded-full bg-muted p-4 mb-4">
          <KeyRound className="h-8 w-8 text-muted-foreground" />
        </div>
        <h3 className="text-lg font-semibold">Create your first API key</h3>
        <p className="text-muted-foreground mb-4">
          API keys let your services call the API without a browser session
        </p>
        <CreateApiKeyDialog />
      </div>
    )
  }

  return <ApiKeyList keys={apiKeys.data} />
}

function PendingApiKeys() {
  return (
    <div className="flex flex-col gap-2">
      {["a", "b", "c"].map((row) => (
        <Skeleton key={row} className="h-10 w-full" />
      ))}
    </div>
  )
}

function ApiKeysSettings() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">API Keys</h1>
          <p className="text-muted-foreground">
            Mint and revoke keys for programmatic access to the API
          </p>
        </div>
        <CreateApiKeyDialog />
      </div>
      <Suspense fallback={<PendingApiKeys />}>
        <ApiKeysContent />
      </Suspense>
    </div>
  )
}
