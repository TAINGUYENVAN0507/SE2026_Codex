import {
  createContext,
  useContext,
  useState,
  type PropsWithChildren,
} from 'react'
import { seedMeetings, type Meeting } from './model'

interface Store {
  meetings: Meeting[]
  update: (id: string, transform: (m: Meeting) => Meeting) => void
  reset: () => void
  remove: (id: string) => void
}
const Context = createContext<Store | null>(null)

export function DemoStore({ children }: PropsWithChildren) {
  // Chỉ giữ dữ liệu cuộc họp mẫu. File nghe thử thuộc về trang đang mở.
  const [meetings, setMeetings] = useState(seedMeetings)
  return (
    <Context.Provider
      value={{
        meetings,
        remove: (id) => {
          setMeetings((items) => items.filter((meeting) => meeting.id !== id))
        },
        reset: () => {
          setMeetings(seedMeetings())
        },
        update: (id, transform) =>
          setMeetings((items) =>
            items.map((m) => (m.id === id ? transform(m) : m)),
          ),
      }}
    >
      {children}
    </Context.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useMeetings() {
  const store = useContext(Context)
  if (!store) throw new Error('Meeting store is missing')
  return store
}
