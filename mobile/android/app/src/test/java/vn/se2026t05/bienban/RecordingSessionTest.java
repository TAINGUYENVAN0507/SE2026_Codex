package vn.se2026t05.bienban;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class RecordingSessionTest {

    private final RecordingSession session = new RecordingSession();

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
