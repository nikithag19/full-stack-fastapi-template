import { createFileRoute, redirect } from "@tanstack/react-router"

import { UsersService } from "@/client"
import AdminApiKeyTable from "@/components/api-keys/AdminApiKeyTable"

export const Route = createFileRoute("/_layout/admin/api-keys")({
  component: AdminApiKeys,
  beforeLoad: async () => {
    const user = await UsersService.readUserMe()
    if (!user.is_superuser) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Admin API Keys - FastAPI Template",
      },
    ],
  }),
})

function AdminApiKeys() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">API Keys</h1>
        <p className="text-muted-foreground">
          Audit and revoke API keys across all users
        </p>
      </div>
      <AdminApiKeyTable />
    </div>
  )
}
