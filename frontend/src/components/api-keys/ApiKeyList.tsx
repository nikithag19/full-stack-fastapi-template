import { useQuery } from "@tanstack/react-query"
import { KeyRound } from "lucide-react"

import { type ApiKeyPublic, ApiKeysService } from "@/client"
import { Badge } from "@/components/ui/badge"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { cn } from "@/lib/utils"
import { CreateApiKeyDialog } from "./CreateApiKeyDialog"
import {
  formatDate,
  formatLastUsed,
  getKeyStatus,
  maskedPrefix,
} from "./constants"
import { RevokeApiKeyDialog } from "./RevokeApiKeyDialog"

function StatusBadge({ apiKey }: { apiKey: ApiKeyPublic }) {
  const status = getKeyStatus(apiKey)
  if (status === "revoked") {
    return <Badge variant="destructive">Revoked</Badge>
  }
  if (status === "expired") {
    return <Badge variant="secondary">Expired</Badge>
  }
  return <Badge variant="outline">Active</Badge>
}

export function ApiKeyList() {
  const { data, isLoading } = useQuery({
    queryKey: ["api-keys"],
    queryFn: () => ApiKeysService.readApiKeys(),
  })

  const keys = data?.data ?? []

  if (isLoading) {
    return <p className="text-muted-foreground">Loading…</p>
  }

  if (keys.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center rounded-lg border border-dashed py-12 text-center">
        <div className="mb-4 rounded-full bg-muted p-4">
          <KeyRound className="size-8 text-muted-foreground" />
        </div>
        <h3 className="text-lg font-semibold">No API keys yet</h3>
        <p className="mb-4 text-muted-foreground">
          Create your first API key to start integrating.
        </p>
        <CreateApiKeyDialog />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <CreateApiKeyDialog />
      </div>
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Prefix</TableHead>
              <TableHead>Scopes</TableHead>
              <TableHead>Rate limit</TableHead>
              <TableHead>Last used</TableHead>
              <TableHead>Created</TableHead>
              <TableHead>Expires</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {keys.map((key) => {
              const isRevoked = getKeyStatus(key) === "revoked"
              return (
                <TableRow
                  key={key.id}
                  className={cn(isRevoked && "opacity-50")}
                >
                  <TableCell className="font-medium">{key.name}</TableCell>
                  <TableCell className="font-mono text-xs text-muted-foreground">
                    {maskedPrefix(key.key_prefix)}
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-wrap gap-1">
                      {(key.scopes ?? []).map((scope) => (
                        <Badge
                          key={scope}
                          variant="secondary"
                          className="font-mono"
                        >
                          {scope}
                        </Badge>
                      ))}
                    </div>
                  </TableCell>
                  <TableCell>{key.rate_limit_per_min}/min</TableCell>
                  <TableCell className="text-muted-foreground">
                    {formatLastUsed(key.last_used_at)}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {formatDate(key.created_at)}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {formatDate(key.expires_at)}
                  </TableCell>
                  <TableCell>
                    <StatusBadge apiKey={key} />
                  </TableCell>
                  <TableCell className="text-right">
                    {!isRevoked && (
                      <RevokeApiKeyDialog
                        apiKeyId={key.id}
                        apiKeyName={key.name}
                      />
                    )}
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}

export default ApiKeyList
