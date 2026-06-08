import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Trash2 } from "lucide-react"
import { useState } from "react"

import { ApiKeysService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface RevokeApiKeyDialogProps {
  apiKeyId: string
  apiKeyName: string
  // Admin revocation hits a different endpoint than user self-revocation.
  variant?: "user" | "admin"
}

export function RevokeApiKeyDialog({
  apiKeyId,
  apiKeyName,
  variant = "user",
}: RevokeApiKeyDialogProps) {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () =>
      variant === "admin"
        ? ApiKeysService.adminRevokeApiKey({ apiKeyId })
        : ApiKeysService.revokeApiKey({ apiKeyId }),
    onSuccess: () => {
      showSuccessToast("API key revoked")
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: variant === "admin" ? ["admin-api-keys"] : ["api-keys"],
      })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <Button
        variant="ghost"
        size="icon"
        onClick={() => setIsOpen(true)}
        aria-label={`Revoke ${apiKeyName}`}
      >
        <Trash2 className="size-4 text-destructive" />
      </Button>
      <DialogContent aria-labelledby="revoke-key-title">
        <DialogHeader>
          <DialogTitle id="revoke-key-title">Revoke API key</DialogTitle>
          <DialogDescription>
            This will immediately stop all requests using this key — continue?
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setIsOpen(false)}
            disabled={mutation.isPending}
          >
            Cancel
          </Button>
          <LoadingButton
            variant="destructive"
            loading={mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            Revoke
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default RevokeApiKeyDialog
