package vn.se2026t05.bienban;

/** Trạng thái của bản ghi hiện tại. Không phụ thuộc Android để test được trên máy thường. */
final class RecordingSession {

    private String state = "idle";
    private long startedAt;
    private long duration;

    void start(long now) {
        state = "recording";
        startedAt = now;
        duration = 0;
    }

    /** @return true nếu đúng lần này kết thúc bản ghi. */
    boolean finish(long now) {
        if (!isRecording()) return false;
        state = "finished";
        duration = now - startedAt;
        return true;
    }

    boolean fail() {
        if (!isRecording()) return false;
        state = "failed";
        return true;
    }

    void reset() {
        state = "idle";
        duration = 0;
    }

    boolean isRecording() {
        return "recording".equals(state);
    }

    boolean isFinished() {
        return "finished".equals(state);
    }

    String state() {
        return state;
    }

    long elapsed(long now) {
        return isRecording() ? now - startedAt : duration;
    }
}
