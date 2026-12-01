import { ReactNode, useLayoutEffect, useRef } from 'react'

type Props = { label: string; className: string; onDismiss: () => void; children: ReactNode }

export default function Modal({ label, className, onDismiss, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])

  return (
    <dialog
      ref={ref}
      aria-label={label}
      className={className}
      onCancel={event => {
        event.preventDefault()
        onDismiss()
      }}
      onClick={event => {
        if (event.target === event.currentTarget) onDismiss()
      }}
    >
      {children}
    </dialog>
  )
}
