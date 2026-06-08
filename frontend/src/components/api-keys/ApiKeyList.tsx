import type { ApiKeyPublic } from "@/client"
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
import RevokeApiKeyDialog from "./RevokeApiKeyDialog"

export function maskPrefix(prefix: string): string {
  return `${prefix.slice(0, 4)}…`
}

export function keyStatus(key: ApiKeyPublic): "active" | "revoked" | "expired" {
  if (key.revoked_at) return "revoked"
  if (key.expires_at && new Date(key.expires_at) <= new Date()) return "expired"
  return "active"
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—"
  return new Date(value).toLocaleDateString()
}

function StatusBadge({ status }: { status: ReturnType<typeof keyStatus> }) {
  if (status === "revoked") {
    return <Badge variant="destructive">Revoked</Badge>
  }
  if (status === "expired") {
    return <Badge variant="outline">Expired</Badge>
  }
  return <Badge variant="secondary">Active</Badge>
}

interface ApiKeyListProps {
  keys: ApiKeyPublic[]
}

const ApiKeyList = ({ keys }: ApiKeyListProps) => {
  return (
    <Table data-testid="api-key-list">
      <TableHeader>
        <TableRow className="hover:bg-transparent">
          <TableHead>Name</TableHead>
          <TableHead>Key</TableHead>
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
          const status = keyStatus(key)
          const revoked = status === "revoked"
          return (
            <TableRow
              key={key.id}
              className={cn(revoked && "opacity-50")}
              data-testid={`api-key-row-${key.id}`}
            >
              <TableCell className="font-medium">{key.name}</TableCell>
              <TableCell>
                <code className="font-mono text-xs text-muted-foreground">
                  fsfa_…_{maskPrefix(key.key_prefix)}
                </code>
              </TableCell>
              <TableCell>
                <div className="flex flex-wrap gap-1">
                  {(key.scopes ?? []).map((scope) => (
                    <Badge key={scope} variant="outline">
                      {scope}
                    </Badge>
                  ))}
                </div>
              </TableCell>
              <TableCell>{key.rate_limit_per_min}/min</TableCell>
              <TableCell className="text-muted-foreground">
                {key.last_used_at ? formatDate(key.last_used_at) : "Never used"}
              </TableCell>
              <TableCell className="text-muted-foreground">
                {formatDate(key.created_at)}
              </TableCell>
              <TableCell className="text-muted-foreground">
                {key.expires_at ? formatDate(key.expires_at) : "Never"}
              </TableCell>
              <TableCell>
                <StatusBadge status={status} />
              </TableCell>
              <TableCell className="text-right">
                {!revoked && (
                  <RevokeApiKeyDialog keyId={key.id} keyName={key.name} />
                )}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}

export default ApiKeyList
