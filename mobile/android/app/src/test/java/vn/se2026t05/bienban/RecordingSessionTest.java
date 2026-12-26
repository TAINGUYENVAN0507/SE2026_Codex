package vn.se2026t05.bienban;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class RecordingSessionTest {

    private final RecordingSession session = new RecordingSession();

    @Test
    public void pauseAndResumeCountOnlyRecordedTime() {
        session.start(100);
        session.setPaused(true, 500);
        session.setPaused(true, 600);
        assertTrue(session.isPaused());
        assertEquals(400, session.elapsed(1_000));
        session.setPaused(false, 1_100);
        session.setPaused(false, 1_200);
        assertEquals(900, session.elapsed(1_600));
        session.setPaused(true, 1_700);
        session.finish(3_000);
        assertEquals(1_000, session.elapsed(4_000));
        assertFalse(session.isPaused());
        assertFalse(session.expired(3_000 + RecordingSession.MAX_PENDING_MS - 1));
        assertTrue(session.expired(3_000 + RecordingSession.MAX_PENDING_MS));
        session.start(9_000);
        assertFalse(session.isPaused());
        assertFalse(session.expired(9_000 + RecordingSession.MAX_PENDING_MS));
    }

    @Test
    public void reservesContainerSpaceWithoutIntegerOverflow() {
        assertEquals(996_148L, RecordingSession.fileLimitBytes(1));
        assertEquals(199 * 1_048_576L, RecordingSession.fileLimitBytes(200));
        assertEquals(4095 * 1_048_576L, RecordingSession.fileLimitBytes(4096));
    }

    @Test(expected = IllegalArgumentException.class)
    public void rejectsUnlimitedFileSize() {
        RecordingSession.fileLimitBytes(0);
    }

    @Test
    public void onlyOwnerOnSameServerCanRecoverAnUnclaimedRecording() {
        session.start(0, "server-a/user-a");
        assertFalse(session.accepts(null));
        assertFalse(session.recoverableBy("server-a/user-a"));
        session.finish(1_000, false, true);
        assertTrue(session.sizeLimitReached());
        assertTrue(session.recoverableBy("server-a/user-a"));
        assertFalse(session.recoverableBy("server-a/user-b"));
        assertFalse(session.recoverableBy("server-b/user-a"));
        assertFalse(session.recoverableBy(null));
        session.reset();
        assertFalse(session.recoverableBy("server-a/user-a"));
        assertFalse(session.sizeLimitReached());
        session.start(2_000);
        session.finish(3_000);
        assertFalse(session.recoverableBy(null));
        assertTrue(session.accepts(null));
        assertFalse(session.accepts("server-a/user-a"));
    }

    @Test
    public void durationTracksServerLimitWithSmallMargin() {
        assertEquals(3_595_000, RecordingSession.durationLimitMs(3_600));
        assertEquals(895_000, RecordingSession.durationLimitMs(900));
        assertEquals(118_800, RecordingSession.durationLimitMs(120));
        assertEquals(990, RecordingSession.durationLimitMs(1));
        assertEquals(Integer.MAX_VALUE, RecordingSession.durationLimitMs(Integer.MAX_VALUE));
    }

    @Test(expected = IllegalArgumentException.class)
    public void invalidLimitCannotStartUnlimitedRecording() {
        RecordingSession.durationLimitMs(0);
    }

    @Test
    public void staleNotificationCannotStopAnotherRecording() {
        session.start(1_000);
        long oldId = session.id();
        assertTrue(session.isCurrent(oldId));
        session.reset();
        session.start(2_000);
        assertFalse(session.isCurrent(oldId));
        assertTrue(session.isCurrent(session.id()));
        session.finish(3_000);
        assertFalse(session.isCurrent(session.id()));
    }

    @Test
    public void interruptedRecordingKeepsItsLengthAndWarningUntilDiscard() {
        session.start(1_000);
        assertTrue(session.finish(4_000, true));
        assertFalse(session.finish(9_000));
        assertEquals(3_000, session.elapsed(10_000));
        assertTrue(session.wasInterrupted());
        session.reset();
        assertFalse(session.wasInterrupted());
        session.start(11_000);
        session.finish(13_000);
        assertFalse(session.wasInterrupted());
    }

    @Test
    public void elapsedGrowsWhileRecordingAndFreezesWhenFinished() {
        session.start(1_000);
        assertEquals("recording", session.state());
        assertEquals(4_000, session.elapsed(5_000));
        assertTrue(session.finish(6_000));
        assertEquals("finished", session.state());
        assertEquals(5_000, session.elapsed(60_000));
    }

    @Test
    public void finishingTwiceKeepsTheFirstLength() {
        session.start(0);
        session.finish(3_000);
        assertFalse(session.finish(9_000));
        assertEquals(3_000, session.elapsed(10_000));
    }

    @Test
    public void onlyARunningRecordingCanFinishOrFail() {
        assertFalse(session.finish(1_000));
        assertFalse(session.fail());
        assertEquals("idle", session.state());
        session.start(0);
        session.finish(2_000);
        assertFalse(session.fail());
        assertEquals("finished", session.state());
    }

    @Test
    public void resetForgetsEverything() {
        session.start(0);
        session.fail();
        assertEquals("failed", session.state());
        session.reset();
        assertEquals("idle", session.state());
        assertEquals(0, session.elapsed(5_000));
    }
}
