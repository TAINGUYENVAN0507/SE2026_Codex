import { EyeIcon } from '@phosphor-icons/react/dist/csr/Eye'
import { EyeSlashIcon } from '@phosphor-icons/react/dist/csr/EyeSlash'
import type { ComponentProps } from 'react'

type Props = Omit<ComponentProps<'input'>, 'type'> & {
  visible: boolean
  onToggle: () => void
  label?: string
}

export function PasswordInput({
  visible,
  onToggle,
  label = 'mật khẩu',
  ...input
}: Props) {
  return (
    <span className="bbauth-control">
      <input
        {...input}
        className="bbauth-input bbauth-input--password"
        type={visible ? 'text' : 'password'}
      />
      <button
        className="bbauth-reveal"
        type="button"
        onClick={onToggle}
        aria-label={(visible ? 'Ẩn ' : 'Hiện ') + label}
        aria-controls={input.id}
        disabled={input.disabled}
      >
        {visible ? <EyeSlashIcon size={22} /> : <EyeIcon size={22} />}
      </button>
    </span>
  )
}
