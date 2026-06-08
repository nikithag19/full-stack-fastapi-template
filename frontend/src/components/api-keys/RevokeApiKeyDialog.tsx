import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { ApiKeysService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface RevokeApiKeyDialogProps {
  keyId: string
  keyName: string
  /** When true, calls the superuser admin endpoint instead of the user one. */
  admin?: boolean
}

const RevokeApiKeyDialog = ({
  keyId,
  keyName,
  admin = false,
}: RevokeApiKeyDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () =>
      admin
        ? ApiKeysService.adminRevokeApiKey({ id: keyId })
        : ApiKeysService.revokeApiKey({ id: keyId }),
    onSuccess: () => {
      showSuccessToast("API key revoked")
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: [admin ? "admin-api-keys" : "api-keys"],
      })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button
          variant="destructive"
          size="sm"
          data-testid={`revoke-key-${keyId}`}
        >
          Revoke
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            mutation.mutate()
          }}
        >
          <DialogHeader>
            <DialogTitle>Revoke API key</DialogTitle>
            <DialogDescription>
              This will immediately stop all requests using{" "}
              <strong>{keyName}</strong> — continue? This action cannot be
              undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="mt-4">
            <DialogClose asChild>
              <Button variant="outline" disabled={mutation.isPending}>
                Cancel
              </Button>
            </DialogClose>
            <LoadingButton
              variant="destructive"
              type="submit"
              loading={mutation.isPending}
            >
              Revoke
            </LoadingButton>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default RevokeApiKeyDialog
