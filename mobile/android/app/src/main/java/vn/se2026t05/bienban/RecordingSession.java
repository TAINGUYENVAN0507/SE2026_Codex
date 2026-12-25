package vn.se2026t05.bienban;

/** Trạng thái của bản ghi hiện tại. Không phụ thuộc Android để test được trên máy thường. */
final class RecordingSession {

    private String state = "idle";
    private long startedAt;
    private long duration;
    private long id;
    private boolean interrupted;

    /** Chừa 1% nhưng không quá 5 giây cho sai số đóng gói AAC, giống iOS. */
    static int durationLimitMs(int seconds) {
        if (seconds <= 0) throw new IllegalArgumentException("Thời lượng phải lớn hơn 0");
        long limit = seconds * 1_000L;
        return (int) Math.min(Integer.MAX_VALUE, limit - Math.min(5_000L, limit / 100));
    }

    long id() {
        return id;
    }

    boolean isCurrent(long expectedId) {
        return isRecording() && id == expectedId;
    }

    boolean wasInterrupted() {
        return interrupted;
    }

    void start(long now) {
        id++;
        interrupted = false;
        state = "recording";
        startedAt = now;
        duration = 0;
    }

    /** @return true nếu đúng lần này kết thúc bản ghi. */
    boolean finish(long now) {
        return finish(now, false);
    }

    boolean finish(long now, boolean interrupted) {
        if (!isRecording()) return false;
        this.interrupted = interrupted;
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
        interrupted = false;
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
