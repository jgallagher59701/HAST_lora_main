#ifndef SdLogger_h
#define SdLogger_h

/**
 * Hardware-independent SD-card logging policy (BUG-002, FR-002, FR-011,
 * NFR-004). The policy - check every step, re-initialize the card and retry
 * once on failure, skip only the failed line, and re-initialize before the
 * next line after a failure - lives here so it can be unit-tested on the host.
 * The SdFat calls live behind the LogSink interface, implemented in
 * main-node.cc.
 */

#include <stdint.h>

/** One step of appending a line, used to say where a write failed. */
enum class SdLogStep : uint8_t {
    none,    ///< no failure
    reinit,  ///< re-initializing the card
    open,    ///< opening the file for append
    write,   ///< writing the line
    close    ///< closing (flushing) the file
};

/** The SD card and file operations the logger needs; adapters wrap SdFat. */
class LogSink {
public:
    /** Open (create if needed) file_name for appending; true on success. */
    virtual bool open_append(const char *file_name) = 0;
    /** Write text plus a line ending to the open file; true only if all of it was written. */
    virtual bool write_line(const char *text) = 0;
    /** Close the open file, flushing it to the card; true on success. */
    virtual bool close() = 0;
    /** Re-initialize the card and file system; true on success. */
    virtual bool reinit() = 0;
    /** Card-level error code of the last failure (SdFat errorCode()), 0 if none. */
    virtual uint8_t card_error() = 0;
    /** File-level error flags of the last failure (SdFat getError()), 0 if none. */
    virtual uint8_t file_error() = 0;

protected:
    ~LogSink() = default;
};

/** What happened to one line. */
enum class SdLogStatus : uint8_t {
    saved,              ///< written on the first attempt
    saved_after_retry,  ///< first attempt failed; written after re-init and retry
    not_saved,          ///< failed, and the retry (or the re-init) failed too
    card_unavailable    ///< card was down and couldn't be re-initialized; nothing attempted
};

/** Result of SdLogger::append_line(). Step and errors describe the first failure. */
struct SdLogResult {
    SdLogStatus status;
    SdLogStep failed_step;
    uint8_t card_error;
    uint8_t file_error;
};

/** Appends lines to a file through a LogSink, re-initializing and retrying on failure. */
class SdLogger {
public:
    /** card_ok: whether the card was initialized at boot. */
    SdLogger(LogSink &sink, bool card_ok) : d_sink(sink), d_card_ok(card_ok) {}

    /**
     * Append text as one line of file_name. If the card was down, re-init it
     * first. If open, write or close fails, re-init and retry once (NFR-004).
     * Only this line is skipped on failure; the next call tries again.
     */
    SdLogResult append_line(const char *file_name, const char *text);

    /** Set whether the card is usable, e.g. after the boot-time init in setup(). */
    void set_card_ok(bool card_ok) { d_card_ok = card_ok; }

    /** True if the last operation left the card usable. */
    bool card_ok() const { return d_card_ok; }

private:
    LogSink &d_sink;
    bool d_card_ok;

    SdLogStep attempt(const char *file_name, const char *text);
};

/** True if result means the line was not written (caller latches the fault LED). */
inline bool sd_log_failed(const SdLogResult &result) {
    return result.status == SdLogStatus::not_saved || result.status == SdLogStatus::card_unavailable;
}

/** True if result reports any failure, recovered or not. */
inline bool sd_log_had_error(const SdLogResult &result) {
    return result.status != SdLogStatus::saved;
}

/** Short name of a step, for log messages ("open", "write", ...). */
const char *sd_log_step_name(SdLogStep step);

#endif  // SdLogger_h
