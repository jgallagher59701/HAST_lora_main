// Native tests for the SD logging policy (BUG-002, FR-002, FR-011, NFR-004).

#include "SdLogger.h"

#include <string.h>
#include <unity.h>

// A fake card. Each fail_* counter makes that many upcoming calls fail.
class FakeSink : public LogSink {
public:
    int fail_open = 0;
    int fail_write = 0;
    int fail_close = 0;
    int fail_reinit = 0;

    int opens = 0;
    int writes = 0;
    int closes = 0;
    int reinits = 0;

    bool is_open = false;
    char lines[8][64] = {};
    int line_count = 0;  // lines actually stored on the "card"
    char pending[64] = {};
    bool has_pending = false;

    bool open_append(const char *) override {
        ++opens;
        if (fail_open > 0) {
            --fail_open;
            return false;
        }
        is_open = true;
        return true;
    }

    bool write_line(const char *text) override {
        ++writes;
        if (fail_write > 0) {
            --fail_write;
            return false;
        }
        strncpy(pending, text, sizeof(pending) - 1);
        has_pending = true;
        return true;
    }

    bool close() override {
        ++closes;
        is_open = false;
        bool ok = true;
        if (fail_close > 0) {
            --fail_close;
            ok = false;
        }
        // Like SdFat: data reach the card only on a successful close.
        if (ok && has_pending && line_count < 8)
            strncpy(lines[line_count++], pending, sizeof(lines[0]) - 1);
        has_pending = false;
        return ok;
    }

    bool reinit() override {
        ++reinits;
        if (fail_reinit > 0) {
            --fail_reinit;
            return false;
        }
        return true;
    }

    uint8_t card_error() override { return 0x0c; }
    uint8_t file_error() override { return 0x01; }
};

// Unity compares ints; enum class values need an explicit cast.
#define ASSERT_ENUM(expected, actual) TEST_ASSERT_EQUAL_INT(static_cast<int>(expected), static_cast<int>(actual))

static const char *FILE_NAME = "Sensor_data.csv";

void setUp() {}
void tearDown() {}

void test_saved_first_time() {
    FakeSink sink;
    SdLogger logger(sink, true);

    SdLogResult r = logger.append_line(FILE_NAME, "a");

    ASSERT_ENUM(SdLogStatus::saved, r.status);
    TEST_ASSERT_FALSE(sd_log_had_error(r));
    TEST_ASSERT_EQUAL(1, sink.line_count);
    TEST_ASSERT_EQUAL_STRING("a", sink.lines[0]);
    TEST_ASSERT_EQUAL(0, sink.reinits);
}

// BUG-002: the write fails (the card can't read the sector it appends to);
// the old code reported nothing. Now it's reported and retried after re-init.
void test_write_failure_is_reported_and_retried() {
    FakeSink sink;
    sink.fail_write = 1;
    SdLogger logger(sink, true);

    SdLogResult r = logger.append_line(FILE_NAME, "a");

    ASSERT_ENUM(SdLogStatus::saved_after_retry, r.status);
    ASSERT_ENUM(SdLogStep::write, r.failed_step);
    TEST_ASSERT_EQUAL_HEX8(0x0c, r.card_error);
    TEST_ASSERT_TRUE(sd_log_had_error(r));
    TEST_ASSERT_FALSE(sd_log_failed(r));
    TEST_ASSERT_EQUAL(1, sink.reinits);
    TEST_ASSERT_EQUAL(1, sink.line_count);
    TEST_ASSERT_FALSE(sink.is_open);
}

void test_close_failure_is_a_failure() {
    FakeSink sink;
    sink.fail_close = 1;
    SdLogger logger(sink, true);

    SdLogResult r = logger.append_line(FILE_NAME, "a");

    ASSERT_ENUM(SdLogStatus::saved_after_retry, r.status);
    ASSERT_ENUM(SdLogStep::close, r.failed_step);
    TEST_ASSERT_EQUAL(1, sink.line_count);
}

void test_open_failure_is_retried() {
    FakeSink sink;
    sink.fail_open = 1;
    SdLogger logger(sink, true);

    SdLogResult r = logger.append_line(FILE_NAME, "a");

    ASSERT_ENUM(SdLogStatus::saved_after_retry, r.status);
    ASSERT_ENUM(SdLogStep::open, r.failed_step);
    TEST_ASSERT_EQUAL(1, sink.line_count);
}

// NFR-004 / BUG-002 regression: a line that fails twice is skipped, but the
// next line is still attempted (the old code turned logging off until reboot).
void test_failure_skips_only_that_line() {
    FakeSink sink;
    sink.fail_write = 2;
    SdLogger logger(sink, true);

    SdLogResult r1 = logger.append_line(FILE_NAME, "a");
    ASSERT_ENUM(SdLogStatus::not_saved, r1.status);
    TEST_ASSERT_TRUE(sd_log_failed(r1));
    TEST_ASSERT_FALSE(logger.card_ok());

    SdLogResult r2 = logger.append_line(FILE_NAME, "b");
    ASSERT_ENUM(SdLogStatus::saved, r2.status);
    TEST_ASSERT_TRUE(logger.card_ok());
    TEST_ASSERT_EQUAL(1, sink.line_count);
    TEST_ASSERT_EQUAL_STRING("b", sink.lines[0]);
    // re-init for the retry of "a", and again before "b"
    TEST_ASSERT_EQUAL(2, sink.reinits);
}

void test_reinit_failure_during_retry() {
    FakeSink sink;
    sink.fail_write = 1;
    sink.fail_reinit = 1;
    SdLogger logger(sink, true);

    SdLogResult r = logger.append_line(FILE_NAME, "a");

    ASSERT_ENUM(SdLogStatus::not_saved, r.status);
    ASSERT_ENUM(SdLogStep::write, r.failed_step);
    TEST_ASSERT_EQUAL(0, sink.line_count);
    TEST_ASSERT_FALSE(logger.card_ok());
}

// Card failed at boot: each line tries a re-init, and logging resumes once
// the card responds.
void test_card_down_at_boot_recovers() {
    FakeSink sink;
    sink.fail_reinit = 1;
    SdLogger logger(sink, false);

    SdLogResult r1 = logger.append_line(FILE_NAME, "a");
    ASSERT_ENUM(SdLogStatus::card_unavailable, r1.status);
    ASSERT_ENUM(SdLogStep::reinit, r1.failed_step);
    TEST_ASSERT_TRUE(sd_log_failed(r1));
    TEST_ASSERT_EQUAL(0, sink.opens);

    SdLogResult r2 = logger.append_line(FILE_NAME, "b");
    ASSERT_ENUM(SdLogStatus::saved, r2.status);
    TEST_ASSERT_EQUAL(1, sink.line_count);
    TEST_ASSERT_EQUAL_STRING("b", sink.lines[0]);
}

void test_step_names() {
    TEST_ASSERT_EQUAL_STRING("open", sd_log_step_name(SdLogStep::open));
    TEST_ASSERT_EQUAL_STRING("write", sd_log_step_name(SdLogStep::write));
    TEST_ASSERT_EQUAL_STRING("close", sd_log_step_name(SdLogStep::close));
    TEST_ASSERT_EQUAL_STRING("re-init", sd_log_step_name(SdLogStep::reinit));
}

int main(int, char **) {
    UNITY_BEGIN();
    RUN_TEST(test_saved_first_time);
    RUN_TEST(test_write_failure_is_reported_and_retried);
    RUN_TEST(test_close_failure_is_a_failure);
    RUN_TEST(test_open_failure_is_retried);
    RUN_TEST(test_failure_skips_only_that_line);
    RUN_TEST(test_reinit_failure_during_retry);
    RUN_TEST(test_card_down_at_boot_recovers);
    RUN_TEST(test_step_names);
    return UNITY_END();
}
