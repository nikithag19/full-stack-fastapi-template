import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Check, Copy, Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type ApiKeyCreate, ApiKeysService } from "@/client"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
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
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const API_KEY_SCOPES = [
  { value: "items:read", label: "items:read — read items" },
  { value: "items:write", label: "items:write — create, update, delete items" },
  { value: "users:read", label: "users:read — read your user profile" },
] as const

const RATE_LIMITS = ["60", "300", "1000"] as const
const EXPIRY_OPTIONS = [
  { value: "never", label: "Never" },
  { value: "30", label: "30 days" },
  { value: "90", label: "90 days" },
  { value: "365", label: "1 year" },
] as const

const formSchema = z.object({
  name: z
    .string()
    .min(1, { message: "Name is required" })
    .max(64, { message: "Name must be at most 64 characters" }),
  scopes: z.array(z.string()).min(1, { message: "Select at least one scope" }),
  rate_limit_per_min: z.enum(RATE_LIMITS),
  expires: z.enum(["never", "30", "90", "365"]),
})

type FormData = z.infer<typeof formSchema>

/**
 * Copy text to the clipboard, falling back to a hidden textarea +
 * execCommand for non-secure contexts where navigator.clipboard is
 * unavailable.
 */
async function copyText(text: string): Promise<boolean> {
  if (navigator?.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // fall through to legacy path
    }
  }
  const textarea = document.createElement("textarea")
  textarea.value = text
  textarea.style.position = "fixed"
  textarea.style.opacity = "0"
  document.body.appendChild(textarea)
  textarea.select()
  try {
    return document.execCommand("copy")
  } catch {
    return false
  } finally {
    document.body.removeChild(textarea)
  }
}

function OneTimeKeyDisplay({
  rawKey,
  onDismiss,
}: {
  rawKey: string
  onDismiss: () => void
}) {
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    const ok = await copyText(rawKey)
    if (ok) {
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }

  // The enclosing Radix DialogContent renders role="dialog" and wires
  // aria-labelledby to this DialogTitle automatically.
  return (
    <section aria-labelledby="one-time-key-title">
      <DialogHeader>
        <DialogTitle id="one-time-key-title">Save your API key</DialogTitle>
        <DialogDescription>
          This is the only time the full key will be shown. Store it somewhere
          safe — you will not be able to see it again.
        </DialogDescription>
      </DialogHeader>
      <div className="flex items-center gap-2 my-4">
        <code
          data-testid="raw-api-key"
          className="flex-1 break-all rounded bg-muted px-3 py-2 font-mono text-sm"
        >
          {rawKey}
        </code>
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={handleCopy}
          aria-label="Copy API key"
        >
          {copied ? (
            <Check className="size-4 text-green-500" />
          ) : (
            <Copy className="size-4" />
          )}
        </Button>
      </div>
      <DialogFooter>
        <Button type="button" onClick={onDismiss}>
          I've saved it
        </Button>
      </DialogFooter>
    </section>
  )
}

const CreateApiKeyDialog = () => {
  const [isOpen, setIsOpen] = useState(false)
  // The raw key lives ONLY in this state while the one-time modal is
  // open; dismissing the modal clears it permanently.
  const [rawKey, setRawKey] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      name: "",
      scopes: [],
      rate_limit_per_min: "60",
      expires: "never",
    },
  })

  const mutation = useMutation({
    mutationFn: (data: ApiKeyCreate) =>
      ApiKeysService.createApiKey({ requestBody: data }),
    onSuccess: (created) => {
      showSuccessToast("API key created successfully")
      form.reset()
      setRawKey(created.key)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["api-keys"] })
    },
  })

  const onSubmit = (data: FormData) => {
    mutation.mutate({
      name: data.name,
      scopes: data.scopes,
      rate_limit_per_min: Number(data.rate_limit_per_min),
      expires_in_days: data.expires === "never" ? null : Number(data.expires),
    })
  }

  const handleOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (!open) {
      // Never retain the raw key once the dialog closes.
      setRawKey(null)
      form.reset()
    }
  }

  const dismissKey = () => {
    setRawKey(null)
    setIsOpen(false)
  }

  return (
    <Dialog open={isOpen} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button data-testid="create-api-key-button">
          <Plus className="mr-2" />
          Create new key
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        {rawKey ? (
          <OneTimeKeyDisplay rawKey={rawKey} onDismiss={dismissKey} />
        ) : (
          <>
            <DialogHeader>
              <DialogTitle>Create API key</DialogTitle>
              <DialogDescription>
                Name the key, pick its scopes, rate limit and expiry. The key is
                shown once after creation.
              </DialogDescription>
            </DialogHeader>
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
                            placeholder="e.g. Production webhook"
                            maxLength={64}
                            {...field}
                          />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="scopes"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>
                          Scopes <span className="text-destructive">*</span>
                        </FormLabel>
                        <div className="flex flex-col gap-2">
                          {API_KEY_SCOPES.map((scope) => (
                            <div
                              key={scope.value}
                              className="flex items-center gap-3"
                            >
                              <Checkbox
                                id={`scope-${scope.value}`}
                                checked={field.value.includes(scope.value)}
                                onCheckedChange={(checked) => {
                                  field.onChange(
                                    checked
                                      ? [...field.value, scope.value]
                                      : field.value.filter(
                                          (s) => s !== scope.value,
                                        ),
                                  )
                                }}
                              />
                              <Label
                                htmlFor={`scope-${scope.value}`}
                                className="text-sm font-normal"
                              >
                                {scope.label}
                              </Label>
                            </div>
                          ))}
                        </div>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="rate_limit_per_min"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Rate limit</FormLabel>
                        <Select
                          onValueChange={field.onChange}
                          value={field.value}
                        >
                          <FormControl>
                            <SelectTrigger aria-label="Rate limit">
                              <SelectValue />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            {RATE_LIMITS.map((limit) => (
                              <SelectItem key={limit} value={limit}>
                                {limit}/min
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
                    name="expires"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Expires</FormLabel>
                        <Select
                          onValueChange={field.onChange}
                          value={field.value}
                        >
                          <FormControl>
                            <SelectTrigger aria-label="Expires">
                              <SelectValue />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            {EXPIRY_OPTIONS.map((option) => (
                              <SelectItem
                                key={option.value}
                                value={option.value}
                              >
                                {option.label}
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
                  <DialogClose asChild>
                    <Button variant="outline" disabled={mutation.isPending}>
                      Cancel
                    </Button>
                  </DialogClose>
                  <LoadingButton type="submit" loading={mutation.isPending}>
                    Create key
                  </LoadingButton>
                </DialogFooter>
              </form>
            </Form>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default CreateApiKeyDialog
