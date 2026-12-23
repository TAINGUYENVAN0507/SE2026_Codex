import { EyeIcon } from '@phosphor-icons/react/dist/csr/Eye'
import { EyeSlashIcon } from '@phosphor-icons/react/dist/csr/EyeSlash'
import type { ComponentProps } from 'react'

type Props = Omit<ComponentProps<'input'>, 'type'> & {
  visible: boolean
  onToggle: () => void
}

export function PasswordInput({ visible, onToggle, ...input }: Props) {
  return (
    <span className="password-field">
      <input {...input} type={visible ? 'text' : 'password'} />
      <button
        className="icon-button"
        type="button"
        onClick={onToggle}
        aria-label={visible ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
      >
        {visible ? <EyeSlashIcon /> : <EyeIcon />}
      </button>
    </span>
  )
}
