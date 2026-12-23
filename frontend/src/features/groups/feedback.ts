import { ApiError, errorMessageForCode } from '../../api/errors'
export function groupError(error: unknown) {
  return error instanceof ApiError
    ? errorMessageForCode(error.code)
    : 'Không thể kết nối. Hãy thử lại.'
}
