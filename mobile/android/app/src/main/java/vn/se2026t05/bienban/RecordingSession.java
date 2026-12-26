package vn.se2026t05.bienban;

/** Trạng thái của bản ghi hiện tại. Không phụ thuộc Android để test được trên máy thường. */
final class RecordingSession {

    private String state = "idle";
    private long startedAt;
    private long duration;
    private boolean paused;
    private long finishedAt;
    static final long MAX_PENDING_MS = 30 * 60_000L;
    private long id;
    private boolean interrupted;
    private boolean sizeLimitReached;
    private String owner;

    /** Chừa 5% (tối đa 1 MiB) cho phần đóng gói và các khung đã đệm khi bộ ghi dừng. */
    static long fileLimitBytes(int maxUploadMb) {
        if (maxUploadMb <= 0) throw new IllegalArgumentException("Dung lượng phải lớn hơn 0");
        long bytes = maxUploadMb * 1_048_576L;
        return bytes - Math.min(bytes / 20, 1_048_576L);
    }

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
        start(now, null);
    }

    void start(long now, String owner) {
        id++;
        this.owner = owner;
        paused = false;
        interrupted = false;
        sizeLimitReached = false;
        state = "recording";
        startedAt = now;
        duration = 0;
    }

    boolean accepts(String caller) {
        // Trang cũ chưa gửi danh tính. Phiên do trang cũ tạo không được phép khôi phục sau khi dừng.
        if (!isRecording() && !isFinished()) return true;
        return owner == null ? caller == null : owner.equals(caller);
    }

    boolean recoverableBy(String caller) {
        return isFinished() && owner != null && owner.equals(caller);
    }

    boolean sizeLimitReached() {
        return sizeLimitReached;
    }

    boolean isPaused() {
        return isRecording() && paused;
    }

    void setPaused(boolean value, long now) {
        if (!isRecording() || paused == value) return;
        if (value) duration = elapsed(now);
        else startedAt = now;
        paused = value;
    }

    boolean expired(long now) {
        return isFinished() && now - finishedAt >= MAX_PENDING_MS;
    }

    /** @return true nếu đúng lần này kết thúc bản ghi. */
    boolean finish(long now) {
        return finish(now, false);
    }

    boolean finish(long now, boolean interrupted) {
        return finish(now, interrupted, false);
    }

    boolean finish(long now, boolean interrupted, boolean sizeLimitReached) {
        if (!isRecording()) return false;
        this.interrupted = interrupted;
        this.sizeLimitReached = sizeLimitReached;
        duration = elapsed(now);
        finishedAt = now;
        state = "finished";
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
        sizeLimitReached = false;
        owner = null;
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
        return isRecording() && !paused ? duration + now - startedAt : duration;
    }
}
