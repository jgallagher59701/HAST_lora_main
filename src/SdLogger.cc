/**
 * Hardware-independent SD-card logging policy (BUG-002). See SdLogger.h.
 */

#include "SdLogger.h"

const char *sd_log_step_name(SdLogStep step) {
    switch (step) {
        case SdLogStep::none:
            return "none";
        case SdLogStep::reinit:
            return "re-init";
        case SdLogStep::open:
            return "open";
        case SdLogStep::write:
            return "write";
        case SdLogStep::close:
            return "close";
    }
    return "unknown";
}

// One open-write-close cycle. Returns the step that failed, or none.
SdLogStep SdLogger::attempt(const char *file_name, const char *text) {
    if (!d_sink.open_append(file_name))
        return SdLogStep::open;

    if (!d_sink.write_line(text)) {
        d_sink.close();  // release the file; the write already failed
        return SdLogStep::write;
    }

    if (!d_sink.close())
        return SdLogStep::close;

    return SdLogStep::none;
}

SdLogResult SdLogger::append_line(const char *file_name, const char *text) {
    // The card was down after boot or after the last failure: try to bring it
    // back before writing, so logging recovers without a reset.
    if (!d_card_ok) {
        if (!d_sink.reinit())
            return {SdLogStatus::card_unavailable, SdLogStep::reinit, d_sink.card_error(), d_sink.file_error()};
        d_card_ok = true;
    }

    SdLogStep failed = attempt(file_name, text);
    if (failed == SdLogStep::none)
        return {SdLogStatus::saved, SdLogStep::none, 0, 0};

    // Record the first failure before the re-init clears the error state.
    SdLogResult result = {SdLogStatus::not_saved, failed, d_sink.card_error(), d_sink.file_error()};

    // NFR-004: re-init the card and retry this line once.
    if (d_sink.reinit() && attempt(file_name, text) == SdLogStep::none) {
        result.status = SdLogStatus::saved_after_retry;
        return result;
    }

    // Skip only this line; the next call re-inits first.
    d_card_ok = false;
    return result;
}
