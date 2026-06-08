import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Check, Copy, Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { ApiKeysService, type ApiKeyWithSecret } from "@/client"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { useCopyToClipboard } from "@/hooks/useCopyToClipboard"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import {
  AVAILABLE_SCOPES,
  EXPIRY_OPTIONS,
  RATE_LIMIT_OPTIONS,
} from "./constants"

const formSchema = z.object({
  name: z
    .string()
    .min(1, { message: "Name is required" })
    .max(64, { message: "Name must be 64 characters or fewer" }),
  scopes: z.array(z.string()).min(1, { message: "Select at least one scope" }),
  rateLimit: z.string(),
  expiry: z.string(),
})

type FormData = z.infer<typeof formSchema>

/**
 * One-time display of the freshly minted raw token. The raw key lives only in
 * this component's local state and is cleared the moment the dialog closes — it
 * is never persisted to storage or lifted into a parent.
 */
function SecretDisplay({
  secret,
  onDone,
}: {
  secret: string
  onDone: () => void
}) {
  const [copiedText, copy] = useCopyToClipboard()
  const isCopied = copiedText === secret

  return (
    <fieldset className="flex flex-col gap-4" aria-label="Your new API key">
      <p className="text-sm text-muted-foreground">
        Copy your API key now. For your security, it won't be shown again.
      </p>
      <div className="flex items-center gap-2 rounded-md border bg-muted p-3">
        <code className="flex-1 break-all font-mono text-sm">{secret}</code>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={() => copy(secret)}
          aria-label="Copy API key"
        >
          {isCopied ? (
            <Check className="size-4 text-green-500" />
          ) : (
            <Copy className="size-4" />
          )}
        </Button>
      </div>
      <DialogFooter>
        <Button type="button" onClick={onDone}>
          I've saved it
        </Button>
      </DialogFooter>
    </fieldset>
  )
}

export function CreateApiKeyDialog() {
  const [isOpen, setIsOpen] = useState(false)
  // Holds the raw token only between creation and dismissal.
  const [secret, setSecret] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    defaultValues: {
      name: "",
      scopes: [],
      rateLimit: "60",
      expiry: "never",
    },
  })

  const mutation = useMutation({
    mutationFn: (data: FormData) => {
      const expiry = EXPIRY_OPTIONS.find((o) => o.value === data.expiry)
      return ApiKeysService.createApiKey({
        requestBody: {
          name: data.name,
          scopes: data.scopes,
          rate_limit_per_min: Number(data.rateLimit),
          expires_in_days: expiry?.days ?? null,
        },
      })
    },
    onSuccess: (created: ApiKeyWithSecret) => {
      // Reveal the raw token exactly once.
      setSecret(created.key)
      showSuccessToast("API key created")
      form.reset()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["api-keys"] })
    },
  })

  const handleOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (!open) {
      // Forget the secret as soon as the dialog leaves the screen.
      setSecret(null)
      form.reset()
    }
  }

  const onSubmit = (data: FormData) => {
    mutation.mutate(data)
  }

  return (
    <Dialog open={isOpen} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="mr-2" />
          Create new key
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md" aria-labelledby="create-key-title">
        <DialogHeader>
          <DialogTitle id="create-key-title">
            {secret ? "API key created" : "Create API key"}
          </DialogTitle>
          <DialogDescription>
            {secret
              ? "Store this key somewhere safe."
              : "Name the key, choose its scopes, rate limit and expiry."}
          </DialogDescription>
        </DialogHeader>

        {secret ? (
          <SecretDisplay
            secret={secret}
            onDone={() => handleOpenChange(false)}
          />
        ) : (
          <Form {...form}>
            <form onSubmit={form.handleSubmit(onSubmit)}>
              <div className="grid gap-4 py-4">
                <FormField
                  control={form.control}
                  name="name"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>
                        Name <span className="text-destructive">*</span>
                      </FormLabel>
                      <FormControl>
                        <Input
                          placeholder="Production webhook"
                          {...field}
                          required
                        />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                <FormField
                  control={form.control}
                  name="scopes"
                  render={() => (
                    <FormItem>
                      <FormLabel>
                        Scopes <span className="text-destructive">*</span>
                      </FormLabel>
                      <div className="flex flex-col gap-2">
                        {AVAILABLE_SCOPES.map((scope) => (
                          <FormField
                            key={scope.value}
                            control={form.control}
                            name="scopes"
                            render={({ field }) => (
                              <FormItem className="flex flex-row items-center gap-2 space-y-0">
                                <FormControl>
                                  <Checkbox
                                    checked={field.value?.includes(scope.value)}
                                    onCheckedChange={(checked) => {
                                      const next = checked
                                        ? [...field.value, scope.value]
                                        : field.value.filter(
                                            (v) => v !== scope.value,
                                          )
                                      field.onChange(next)
                                    }}
                                    aria-label={scope.label}
                                  />
                                </FormControl>
                                <FormLabel className="font-mono text-sm font-normal">
                                  {scope.label}
                                </FormLabel>
                              </FormItem>
                            )}
                          />
                        ))}
                      </div>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                <FormField
                  control={form.control}
                  name="rateLimit"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Rate limit</FormLabel>
                      <Select
                        onValueChange={field.onChange}
                        value={field.value}
                      >
                        <FormControl>
                          <SelectTrigger>
                            <SelectValue />
                          </SelectTrigger>
                        </FormControl>
                        <SelectContent>
                          {RATE_LIMIT_OPTIONS.map((o) => (
                            <SelectItem key={o.value} value={o.value}>
                              {o.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                <FormField
                  control={form.control}
                  name="expiry"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Expires</FormLabel>
                      <Select
                        onValueChange={field.onChange}
                        value={field.value}
                      >
                        <FormControl>
                          <SelectTrigger>
                            <SelectValue />
                          </SelectTrigger>
                        </FormControl>
                        <SelectContent>
                          {EXPIRY_OPTIONS.map((o) => (
                            <SelectItem key={o.value} value={o.value}>
                              {o.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </div>

              <DialogFooter>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => handleOpenChange(false)}
                  disabled={mutation.isPending}
                >
                  Cancel
                </Button>
                <LoadingButton type="submit" loading={mutation.isPending}>
                  Create key
                </LoadingButton>
              </DialogFooter>
            </form>
          </Form>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default CreateApiKeyDialog
