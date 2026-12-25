package vn.se2026t05.bienban;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class RecordingSessionTest {

    private final RecordingSession session = new RecordingSession();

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
