import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { useState } from "react"

import { ApiKeysService } from "@/client"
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { cn } from "@/lib/utils"
import {
  type ApiKeyStatus,
  AVAILABLE_SCOPES,
  formatDate,
  formatLastUsed,
  getKeyStatus,
  maskedPrefix,
} from "./constants"
import { RevokeApiKeyDialog } from "./RevokeApiKeyDialog"

const PAGE_SIZE = 25
const ALL = "all"

export function AdminApiKeyTable() {
  const [userEmail, setUserEmail] = useState("")
  const [status, setStatus] = useState<ApiKeyStatus | typeof ALL>(ALL)
  const [scope, setScope] = useState<string>(ALL)
  const [page, setPage] = useState(0)

  const { data } = useQuery({
    queryKey: ["admin-api-keys", userEmail, status, scope, page],
    queryFn: () =>
      ApiKeysService.adminReadApiKeys({
        userEmail: userEmail || null,
        status: status === ALL ? null : status,
        scope: scope === ALL ? null : scope,
        skip: page * PAGE_SIZE,
        limit: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  })

  const rows = data?.data ?? []
  const total = data?.count ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))

  // Reset to the first page whenever a filter changes.
  const onFilterChange = (fn: () => void) => {
    fn()
    setPage(0)
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="filter-email">User email</Label>
          <Input
            id="filter-email"
            placeholder="Search by email"
            value={userEmail}
            onChange={(e) => onFilterChange(() => setUserEmail(e.target.value))}
            className="w-56"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="filter-status">Status</Label>
          <Select
            value={status}
            onValueChange={(v) =>
              onFilterChange(() => setStatus(v as ApiKeyStatus | typeof ALL))
            }
          >
            <SelectTrigger id="filter-status" className="w-40">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All statuses</SelectItem>
              <SelectItem value="active">Active</SelectItem>
              <SelectItem value="revoked">Revoked</SelectItem>
              <SelectItem value="expired">Expired</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="filter-scope">Scope</Label>
          <Select
            value={scope}
            onValueChange={(v) => onFilterChange(() => setScope(v))}
          >
            <SelectTrigger id="filter-scope" className="w-40">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All scopes</SelectItem>
              {AVAILABLE_SCOPES.map((s) => (
                <SelectItem key={s.value} value={s.value}>
                  {s.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>User</TableHead>
              <TableHead>Name</TableHead>
              <TableHead>Prefix</TableHead>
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
            {rows.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={10}
                  className="h-24 text-center text-muted-foreground"
                >
                  No API keys match these filters.
                </TableCell>
              </TableRow>
            ) : (
              rows.map((key) => {
                const isRevoked = getKeyStatus(key) === "revoked"
                return (
                  <TableRow
                    key={key.id}
                    className={cn(isRevoked && "opacity-50")}
                  >
                    <TableCell>{key.user_email}</TableCell>
                    <TableCell className="font-medium">{key.name}</TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">
                      {maskedPrefix(key.key_prefix)}
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        {(key.scopes ?? []).map((s) => (
                          <Badge
                            key={s}
                            variant="secondary"
                            className="font-mono"
                          >
                            {s}
                          </Badge>
                        ))}
                      </div>
                    </TableCell>
                    <TableCell className="capitalize">
                      {getKeyStatus(key)}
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
                    <TableCell className="text-right">
                      {!isRevoked && (
                        <RevokeApiKeyDialog
                          apiKeyId={key.id}
                          apiKeyName={key.name}
                          variant="admin"
                        />
                      )}
                    </TableCell>
                  </TableRow>
                )
              })
            )}
          </TableBody>
        </Table>
      </div>

      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          {total} key{total === 1 ? "" : "s"} total
        </p>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={page === 0}
            onClick={() => setPage((p) => Math.max(0, p - 1))}
          >
            Previous
          </Button>
          <span className="text-sm text-muted-foreground">
            Page {page + 1} of {pageCount}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page + 1 >= pageCount}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </Button>
        </div>
      </div>
    </div>
  )
}

export default AdminApiKeyTable
