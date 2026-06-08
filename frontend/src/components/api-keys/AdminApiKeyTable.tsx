import { useQuery } from "@tanstack/react-query"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { useState } from "react"

import { ApiKeysService } from "@/client"
import {
  formatDate,
  keyStatus,
  maskPrefix,
} from "@/components/api-keys/ApiKeyList"
import RevokeApiKeyDialog from "@/components/api-keys/RevokeApiKeyDialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { cn } from "@/lib/utils"

const PAGE_SIZE = 25
const STATUS_OPTIONS = ["all", "active", "revoked", "expired"] as const
const SCOPE_OPTIONS = [
  "all",
  "items:read",
  "items:write",
  "users:read",
] as const

type StatusFilter = (typeof STATUS_OPTIONS)[number]
type ScopeFilter = (typeof SCOPE_OPTIONS)[number]

const AdminApiKeyTable = () => {
  const [emailFilter, setEmailFilter] = useState("")
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all")
  const [scopeFilter, setScopeFilter] = useState<ScopeFilter>("all")
  const [page, setPage] = useState(0)

  const { data, isPending } = useQuery({
    queryKey: [
      "admin-api-keys",
      { emailFilter, statusFilter, scopeFilter, page },
    ],
    queryFn: () =>
      ApiKeysService.adminReadApiKeys({
        userEmail: emailFilter || undefined,
        status: statusFilter === "all" ? undefined : statusFilter,
        scope: scopeFilter === "all" ? undefined : scopeFilter,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
    placeholderData: (previous) => previous,
  })

  const count = data?.count ?? 0
  const pageCount = Math.max(1, Math.ceil(count / PAGE_SIZE))

  const updateFilter = <T,>(setter: (value: T) => void) => {
    return (value: T) => {
      setter(value)
      setPage(0)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col sm:flex-row gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="admin-key-email-filter">User email</Label>
          <Input
            id="admin-key-email-filter"
            placeholder="Filter by email…"
            className="w-64"
            value={emailFilter}
            onChange={(e) => updateFilter(setEmailFilter)(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="admin-key-status-filter">Status</Label>
          <Select
            value={statusFilter}
            onValueChange={(v) =>
              updateFilter(setStatusFilter)(v as StatusFilter)
            }
          >
            <SelectTrigger id="admin-key-status-filter" className="w-36">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {STATUS_OPTIONS.map((status) => (
                <SelectItem key={status} value={status}>
                  {status === "all" ? "All statuses" : status}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="admin-key-scope-filter">Scope</Label>
          <Select
            value={scopeFilter}
            onValueChange={(v) =>
              updateFilter(setScopeFilter)(v as ScopeFilter)
            }
          >
            <SelectTrigger id="admin-key-scope-filter" className="w-40">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {SCOPE_OPTIONS.map((scope) => (
                <SelectItem key={scope} value={scope}>
                  {scope === "all" ? "All scopes" : scope}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {isPending ? (
        <div className="flex flex-col gap-2">
          {["a", "b", "c", "d", "e"].map((row) => (
            <Skeleton key={row} className="h-10 w-full" />
          ))}
        </div>
      ) : (
        <Table data-testid="admin-api-key-table">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>User</TableHead>
              <TableHead>Name</TableHead>
              <TableHead>Key</TableHead>
              <TableHead>Scopes</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Rate limit</TableHead>
              <TableHead>Last used</TableHead>
              <TableHead>Created</TableHead>
              <TableHead>Expires</TableHead>
              <TableHead>
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data && data.data.length > 0 ? (
              data.data.map((key) => {
                const status = keyStatus(key)
                const revoked = status === "revoked"
                return (
                  <TableRow
                    key={key.id}
                    className={cn(revoked && "opacity-50")}
                  >
                    <TableCell>{key.user_email}</TableCell>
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
                    <TableCell>
                      {status === "revoked" ? (
                        <Badge variant="destructive">Revoked</Badge>
                      ) : status === "expired" ? (
                        <Badge variant="outline">Expired</Badge>
                      ) : (
                        <Badge variant="secondary">Active</Badge>
                      )}
                    </TableCell>
                    <TableCell>{key.rate_limit_per_min}/min</TableCell>
                    <TableCell className="text-muted-foreground">
                      {key.last_used_at
                        ? formatDate(key.last_used_at)
                        : "Never used"}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {formatDate(key.created_at)}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {key.expires_at ? formatDate(key.expires_at) : "Never"}
                    </TableCell>
                    <TableCell className="text-right">
                      {!revoked && (
                        <RevokeApiKeyDialog
                          keyId={key.id}
                          keyName={key.name}
                          admin
                        />
                      )}
                    </TableCell>
                  </TableRow>
                )
              })
            ) : (
              <TableRow className="hover:bg-transparent">
                <TableCell
                  colSpan={10}
                  className="h-32 text-center text-muted-foreground"
                >
                  No API keys found.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      )}

      <div className="flex items-center justify-between">
        <div className="text-sm text-muted-foreground">
          {count} key{count === 1 ? "" : "s"}
        </div>
        <div className="flex items-center gap-x-2">
          <span className="text-sm text-muted-foreground">
            Page {page + 1} of {pageCount}
          </span>
          <Button
            variant="outline"
            size="sm"
            className="h-8 w-8 p-0"
            onClick={() => setPage((p) => Math.max(0, p - 1))}
            disabled={page === 0}
          >
            <span className="sr-only">Previous page</span>
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="h-8 w-8 p-0"
            onClick={() => setPage((p) => Math.min(pageCount - 1, p + 1))}
            disabled={page >= pageCount - 1}
          >
            <span className="sr-only">Next page</span>
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  )
}

export default AdminApiKeyTable
