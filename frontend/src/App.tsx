import { MessagesPage } from './pages/MessagesPage'
import { GroupsPage } from './pages/GroupsPage'
import { GroupDetailPage } from './pages/GroupDetailPage'
import { Navigate, Route, Routes } from 'react-router-dom'
import { RequireAuth } from './app/RequireAuth'
import { AppShell } from './components/AppShell'
import { DemoStore } from './features/meetings/DemoStore'
import { LoginPage } from './pages/LoginPage'
import { MeetingDetailPage } from './pages/MeetingDetailPage'
import { MeetingProcessingPage } from './pages/MeetingProcessingPage'
import { MeetingListPage } from './pages/MeetingListPage'
import { NewMeetingPage } from './pages/NewMeetingPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { RegisterPage } from './pages/RegisterPage'
import { SessionEvents } from './features/auth/SessionEvents'
import { SettingsPage } from './pages/SettingsPage'

export default function App() {
  return (
    <DemoStore>
      <SessionEvents />
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route element={<RequireAuth />}>
            <Route index element={<Navigate to="/meetings" replace />} />
            <Route path="/meetings" element={<MeetingListPage />} />
            <Route path="/meetings/new" element={<NewMeetingPage />} />
            <Route path="/groups" element={<GroupsPage />} />
            <Route path="/groups/:groupId" element={<GroupDetailPage />} />
            <Route path="/messages" element={<MessagesPage />} />
            <Route
              path="/messages/:conversationId"
              element={<MessagesPage />}
            />
            <Route path="/settings" element={<SettingsPage />} />
            <Route
              path="/meetings/:meetingId/processing"
              element={<MeetingProcessingPage />}
            />
            <Route
              path="/meetings/:meetingId"
              element={<MeetingDetailPage />}
            />
          </Route>
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </DemoStore>
  )
}
