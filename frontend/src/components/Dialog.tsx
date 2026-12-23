import { createPortal } from 'react-dom'
import {
  useEffect,
  useRef,
  type PropsWithChildren,
  type RefObject,
} from 'react'

const focusable =
  'button:not([disabled]),input:not([disabled]),textarea:not([disabled]),select:not([disabled]),a[href],[tabindex="0"]'

export function Dialog({
  title,
  onClose,
  children,
  returnFocusRef,
}: PropsWithChildren<{
  title: string
  onClose: () => void
  returnFocusRef?: RefObject<HTMLElement | null>
}>) {
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const previous =
      returnFocusRef?.current ??
      (document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null)
    const backdrop = panel.current?.closest('.dialog-backdrop')
    const siblings = [...document.body.children].filter(
      (node): node is HTMLElement =>
        node instanceof HTMLElement && node !== backdrop,
    )
    const previousInert = siblings.map((node) => node.inert)
    siblings.forEach((node) => {
      node.inert = true
    })
    const first = panel.current?.querySelector<HTMLElement>(focusable)
    ;(first ?? panel.current)?.focus()
    return () => {
      siblings.forEach((node, index) => {
        node.inert = previousInert[index]
      })
      if (previous?.isConnected) previous.focus()
    }
  }, [returnFocusRef])
  return createPortal(
    <div
      className="dialog-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        ref={panel}
        className="app-dialog"
        role="alertdialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            event.preventDefault()
            event.stopPropagation()
            onClose()
            return
          }
          if (event.key !== 'Tab') return
          const elements = [
            ...(panel.current?.querySelectorAll<HTMLElement>(focusable) ?? []),
          ]
          const first = elements[0]
          const last = elements.at(-1)
          if (!first) {
            event.preventDefault()
            panel.current?.focus()
          } else if (
            event.shiftKey &&
            (document.activeElement === first ||
              document.activeElement === panel.current)
          ) {
            event.preventDefault()
            last?.focus()
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault()
            first.focus()
          }
        }}
      >
        <h2>{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
  )
}
