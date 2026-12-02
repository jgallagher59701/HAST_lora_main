/*
  Main node for the HAST project's leaf node sensor.
  6/27/2020
  by jhrg

  Modified to use the ESP8266 'NodeMCU' board since the AT328 does not
  have enough memory for the SD card, LoRa and real_time_clock clock.
  10/24/20

  And modified again to use the Adafruit Feather M0 (an SAMD21 board
  with LoRa).
  3/25/21
*/

#include <Adafruit_GFX.h>     // Core graphics library
#include <Adafruit_ST7735.h>  // Hardware-specific library for ST7735
#include <Adafruit_ST7789.h>  // Hardware-specific library for ST7789
#include <Arduino.h>
#include <RHReliableDatagram.h>
#include <RH_RF95.h>
#include <RTClib.h>
#include <SPI.h>
#include <SdFat.h>
#include <Wire.h>

#include "SdLogger.h"
#include "TFTDisplay.h"
#include "data_packet.h"
#include "messages.h"
#include "print.h"

#if defined(ARDUINO_SAMD_ZERO) && defined(SERIAL_PORT_USBVIRTUAL)
// Required for Serial on Zero based boards
#define Serial SERIAL_PORT_USBVIRTUAL
#endif

#if BUILD_ESP8266_NODEMCU

#define RFM95_RST D0 // GPIO 16
#define RFM95_INT D2 // GPIO 4
#define RFM95_CS D8  // GPIO 15

#define I2C_SDA D3 // GPIO 0
#define I2C_SCL D1 // GPIO 5

#define SD_CS 10 // SDD3

#define BAUD_RATE 115200

#elif FEATHER_M0

#define DS_3231 1

#define RFM95_INT 3
#define RFM95_CS 8
#define RFM95_RST 4

#define I2C_SDA 20
#define I2C_SCL 21

#define SD_CS 10

#define BAUD_RATE 115200

#elif ROCKET_SCREAM

#define RFM95_INT 2  // RF95 Interrupt
#define RFM95_CS 5   // RF95 SPI CS

#define FLASH_CS 4  // CS for 2MB onboard flash on the SPI bus

#define I2C_SDA 15
#define I2C_SCL 14

#define SD_CS 10

#define BAUD_RATE 115200

#else

#error "Must define on of FEATHER_M0 or BUILD_ESP8266_NODEMCU"

#endif

// Real time clock
#if DS_3231
RTC_DS3231 real_time_clock;  // we are using the DS3231/DS1307 RTC
#else
RTC_DS1307 real_time_clock;
#endif

// Since this is a compile-time option, first set it, compile and upload the
// code. That will set the time to something close to the real time (there is
// some error due to the upload time). Then clear the option, rebuild and
// upload the code _again_. That will enable restart of the main node so it
// uses the time value saved by the RTC (using the battery backup).
//
// Set the value using the platformio.ini file. jhrg 6/25/23
//
// The RTC holds UTC (FR-019). With ADJUST_TIME=1, scripts/build_epoch.py
// passes the host's UTC epoch seconds as BUILD_EPOCH_UTC; __DATE__/__TIME__
// are not used because they are the build machine's local time. TASK-009
#ifndef ADJUST_TIME
#define ADJUST_TIME 0
#endif

#if ADJUST_TIME && !defined(BUILD_EPOCH_UTC)
#error "ADJUST_TIME=1 needs BUILD_EPOCH_UTC; add 'extra_scripts = pre:scripts/build_epoch.py' to this env"
#endif

#define MAIN_NODE_ADDRESS 0

// Site identifier printed with each reading so the host forwarder can tag
// stored records by site (FR-018, ADR-001: [A-Za-z0-9_-], 1-32 characters).
// Set it with -D SITE_ID=\"<id>\" in platformio.ini.
#ifndef SITE_ID
#define SITE_ID "unknown"
#endif

// #define FREQUENCY 915.0
#ifndef FREQUENCY
#define FREQUENCY 902.3
#endif

#ifndef SIGNAL_STRENGTH
#define SIGNAL_STRENGTH 13 // dBm
#endif

// Use these settings:
#define BANDWIDTH 125000
#define SPREADING_FACTOR 10
#define CODING_RATE 5
// RH_CAD_DEFAULT_TIMEOUT 10seconds

#define SD_CARD_MAX_TRIES 3

// Singleton instance of the radio driver
RH_RF95 rf95(RFM95_CS, RFM95_INT);
// Singleton instance for the reliable datagram manager
RHReliableDatagram rf95_manager(rf95, MAIN_NODE_ADDRESS);

// Singletons for the SD card objects
SdFat sd;    // File system object.
SdFile file; // Log file.

#define FILE_NAME "Sensor_data.csv"

bool sd_card_status = false; // true == SD card init'd

// Set whenever an SD card operation fails. Used to leave the status LED lit
// as a simple, persistent fault indicator until per-device status
// indicators (SD card, LoRa, clock) are added in a future hardware
// revision. jhrg 9/12/26
bool sd_card_error = false;

// Given a DateTime instance, return a pointer to static string that holds
// an ISO 8601 print representation of the object. The RTC holds UTC, so the
// string ends in 'Z' (FR-019).
char *iso8601_date_time(DateTime &t) {
    static char date_time_str[32];
    snprintf(date_time_str, sizeof(date_time_str), "%04d-%02d-%02dT%02d:%02d:%02dZ",
             t.year(), t.month(), t.day(), t.hour(), t.minute(), t.second());

    return date_time_str;
}
// SdFat implementation of the logger's card/file operations (BUG-002). The
// policy (check every step, re-init and retry, skip only the failed line) is
// in SdLogger, which is unit-tested on the host.
//
// No noInterrupts() around SdFat calls: with interrupts off, millis() stops
// and SdFat's timeouts never expire, so a wedged card would hang the node
// instead of returning an error. The radio's interrupt is already masked
// inside every SPI transaction because RH_RF95::init() calls
// spiUsingInterrupt() (BUG-002, plan Phase 2).
class SdFatSink : public LogSink {
public:
    bool open_append(const char *file_name) override {
        bool ok = file.open(file_name, O_WRONLY | O_CREAT | O_APPEND);
        d_file_error = ok ? 0 : file.getError();
        return ok;
    }

    // println() appends "\r\n"; anything short of the whole line, or a file
    // error, is a failure. A failed sector read before an append shows up
    // here as 0 bytes and a read error (BUG-002).
    bool write_line(const char *text) override {
        size_t written = file.println(text);
        uint8_t error = file.getError();
        d_file_error = error;
        return written == strlen(text) + 2 && error == 0;
    }

    bool close() override {
        bool ok = file.close();
        if (!ok)
            d_file_error = file.getError();
        return ok;
    }

    bool reinit() override {
        return sd.begin(SD_CS, SPI_HALF_SPEED);
    }

    uint8_t card_error() override {
        return sd.card() ? sd.card()->errorCode() : 0;
    }

    uint8_t file_error() override {
        return d_file_error;
    }

private:
    uint8_t d_file_error = 0;
};

SdFatSink sd_sink;
SdLogger sd_logger(sd_sink, false);  // card state set in setup()

/**
    @brief Print what went wrong with an SD log write, and latch the fault LED.
    Prints nothing for a line saved on the first attempt.
    @param result returned by SdLogger::append_line()
*/
void report_sd_log_result(const SdLogResult &result) {
    switch (result.status) {
        case SdLogStatus::saved:
            return;

        case SdLogStatus::saved_after_retry:
            print("SD log: %s failed (card error 0x%02x, file error 0x%02x); card re-initialized, line saved on retry.\n",
                  sd_log_step_name(result.failed_step), result.card_error, result.file_error);
            break;

        case SdLogStatus::not_saved:
            print("SD log: %s failed (card error 0x%02x, file error 0x%02x); retry failed, line not saved.\n",
                  sd_log_step_name(result.failed_step), result.card_error, result.file_error);
            break;

        case SdLogStatus::card_unavailable:
            print("SD log: card unavailable (re-init failed, card error 0x%02x); line not saved.\n",
                  result.card_error);
            break;
    }

    // Latch the status LED for any SD failure, recovered or not, so a card
    // that needs re-inits to work is noticed (FR-010).
    sd_card_error = true;
}

/**
    @brief log data
    Append data as one line of the log. Failures are reported on serial and
    latch the fault LED; only the failed line is skipped (FR-002, FR-011, NFR-004).
    @param file_name open for append
    @param data write this char string
*/
void log_data(const char *file_name, const char *data) {
    report_sd_log_result(sd_logger.append_line(file_name, data));
}

/**
    @brief Write a header for the new log file.
    @param file_name open/create this file, append if it exists
*/
void write_header(const char *file_name) {
    log_data(file_name, "# Start Log");
    log_data(file_name, "Node, Message, Time, Battery V, Last TX Dur ms, Temp C, Hum %, Status");
}

void status_on() {
    digitalWrite(LED_BUILTIN, HIGH);
}

void status_off() {
    // Leave the LED lit while an SD card error is latched, so it acts as a
    // persistent fault indicator instead of being cleared by the next
    // normal status_off() call (e.g. after handling a received message).
    if (!sd_card_error)
        digitalWrite(LED_BUILTIN, LOW);
}

void yield(unsigned long duration_ms) {
    unsigned long start = millis();
    do {
        yield();
    } while (millis() - start < duration_ms);
}

void print_rfm95_info() {
    Serial.print(F("RFM95 info: "));
    Serial.print(F("RSSI "));
    Serial.print(rf95.lastRssi(), DEC);
    Serial.print(F(" dBm, SNR "));
    Serial.print(rf95.lastSNR(), DEC);
    Serial.print(F(" dB, good/bad packets: "));
    Serial.print(rf95.rxGood(), DEC);
    Serial.print(F("/"));
    Serial.println(rf95.rxBad(), DEC);
}

#define SERIAL_WAIT_TIME 10000      // 10s
#define ONE_SECOND 1000             // ms
#define HALF_SECOND 500             // ms

#ifndef PIO_UNIT_TESTING

void setup() {
    pinMode(LED_BUILTIN, OUTPUT);

    // Deselect both SPI devices before any SPI activity starts. pinMode()
    // does not guarantee an OUTPUT pin starts HIGH, and each device's own
    // driver (RadioHead, SdFat) only asserts its CS for the duration of its
    // own transactions - so without this, whichever device isn't yet
    // initialized may sit selected (LOW) and corrupt the other's traffic on
    // the shared bus. jhrg 9/13/26
    pinMode(RFM95_CS, OUTPUT);
    digitalWrite(RFM95_CS, HIGH);
    pinMode(SD_CS, OUTPUT);
    digitalWrite(SD_CS, HIGH);

    long start_time = millis();
    Serial.begin(BAUD_RATE);
    // wait for the Serial interface to come up or for the SERIAL_WAIT_TIME
    while (!Serial && (millis() - start_time < SERIAL_WAIT_TIME)) {
        status_on();
        delay(ONE_SECOND);
        status_off();
        delay(ONE_SECOND);
    }

    Serial.print(F("boot, firmware version "));
    Serial.println(VERSION);
    Serial.print(F("site: "));
    Serial.println(SITE_ID);

    int sda = I2C_SDA;
    int scl = I2C_SCL;
    Wire.begin(sda, scl);

    // Initialize the TFT display and write the header to the screen. 
    // Note that this sets the pin mode for the TFT CS (TFT_CS) pin,
    // so it must be done before any SPI activity (SD card or LoRa) 
    // that uses the same SPI bus.
    tft_setup();

    // Initialize the SD card at the highest speed supported by the board
    // that is not over 50 MHz. Try a lower speed if SPI errors occur.
    Serial.print(F("Initializing SD card..."));

    // A warm reset (as opposed to a full power cycle) can leave the SD card
    // in a state where the first begin() fails even though the card is
    // fine; retry a few times before giving up. jhrg 9/12/26
    for (int attempt = 0; attempt < SD_CARD_MAX_TRIES && !sd_card_status; ++attempt) {
        sd_card_status = sd.begin(SD_CS, SPI_HALF_SPEED);
        if (!sd_card_status)
            delay(HALF_SECOND);
    }

    if (sd_card_status) {
        Serial.println(F(" OK"));
    } else {
        Serial.println(F(" Couldn't init the SD Card"));
        sd.initErrorPrint(&Serial);
        for (int i = 0; i < 10; ++i) {
            status_on();
            delay(HALF_SECOND);
            status_off();
            delay(HALF_SECOND);
        }
        // Latch the status LED on as a persistent fault indicator.
        sd_card_error = true;
        status_on();
    }

    // Write data header. If the card didn't start, the logger re-inits it
    // before each line, so logging resumes if the card comes back (NFR-004).
    sd_logger.set_card_ok(sd_card_status);
    write_header(FILE_NAME);

    Serial.print(F("Starting receiver..."));

#if FEATHER_M0
    pinMode(RFM95_RST, OUTPUT);
    // LORA manual reset
    digitalWrite(RFM95_RST, LOW);
    delay(20);
    digitalWrite(RFM95_RST, HIGH);
    delay(20);
#endif

    if (rf95_manager.init()) {
        Serial.println(F(" OK"));

        // 6 octets + preamble at SF = 10, CR = 5, BW = 125kHz is 327ms
        // or 207ms, depending on who you ask... Either way, it's more than
        // 200, which is the default. Setting the timeout to 400ms seems
        // to improve the success rate at getting the replay back to the
        // leaf node. jhrg 11/4/20
        rf95_manager.setTimeout(400);

        rf95_manager.setRetries(2);  // default is 3

        // Setup ISM FREQUENCY
        rf95.setFrequency(FREQUENCY);
        // Setup Power,dBm
        rf95.setTxPower(SIGNAL_STRENGTH);
        // Setup Spreading Factor (CPS == 2^n, N is 6 ~ 12)
        rf95.setSpreadingFactor(SPREADING_FACTOR);
        // Setup BandWidth, option: 7800,10400,15600,20800,31200,41700,62500,125000,250000,500000
        rf95.setSignalBandwidth(BANDWIDTH);
        // Setup Coding Rate:5(4/5),6(4/6),7(4/7),8(4/8)
        rf95.setCodingRate4(CODING_RATE);
        // Set the CAD timeout to 10s
        rf95.setCADTimeout(RH_CAD_DEFAULT_TIMEOUT);

        Serial.print(F("Listening on frequency: "));
        Serial.println(FREQUENCY);
    } else {
        Serial.println(F(" receiver initialization failed"));
    }

    if (!real_time_clock.begin()) {
        Serial.println("Couldn't find RTC");
    }

#if ADJUST_TIME
    Serial.println("ADJUST_TIME option set, set time to compiled value (UTC)");

    // When time needs to be set on a new device, or after a power loss, the
    // following line sets the RTC to the UTC date & time this sketch was
    // compiled (FR-019). Each build gets a new value, so this file is always
    // recompiled when ADJUST_TIME=1.
    real_time_clock.adjust(DateTime(static_cast<uint32_t>(BUILD_EPOCH_UTC)));
    // This line sets the RTC with an explicit date & time, for example to set
    // January 21, 2014 at 3am you would call:
    // rtc.adjust(DateTime(2014, 1, 21, 3, 0, 0));
#endif

    Serial.print(F("Startup time: "));
    DateTime t = real_time_clock.now();
    Serial.println(iso8601_date_time(t));

    Serial.flush();

    status_off();
}

#endif  // PIO_UNIT_TESTING

#define MSG_LEN 128

/**
 * Send a response to a node.
 * @param to Send to this node
 * @param response The response bytes
 * @param size The number of bytes to send. Must be less than 251 (RH_RF95_MAX_MESSAGE_LEN)
 * @return True if the response was acknowledged, false if not.
 */
bool send_response(uint8_t to, uint8_t *response, uint8_t size) {
    bool ack_received = false;
    unsigned long start = millis();
    if (rf95_manager.sendtoWait(response, size, to)) {
        char msg[MSG_LEN];
        snprintf(msg, MSG_LEN, "...sent a reply, %ld retransmissions, %ld ms", rf95_manager.retransmissions(), millis() - start);
        Serial.println(msg);
        Serial.flush();
        ack_received = true;
    } else {
        char msg[MSG_LEN];
        snprintf(msg, MSG_LEN, "...reply failed, %ld retransmissions, %ld ms", rf95_manager.retransmissions(), millis() - start);
        Serial.println(msg);
        Serial.flush();
    }

    rf95_manager.resetRetransmissions();

    return ack_received;
}

uint8_t rf95_buf[RH_RF95_MAX_MESSAGE_LEN];

#ifndef PIO_UNIT_TESTING

void loop() {
    if (rf95_manager.available()) {
        status_on();

        Serial.println();
        Serial.print(F("Current time: "));
        DateTime t = real_time_clock.now();
        Serial.println(iso8601_date_time(t));

        uint8_t len = sizeof(rf95_buf);
        uint8_t from, to, id, header;
        if (rf95_manager.recvfromAck(rf95_buf, &len, &from, &to, &id, &header)) {
            print("Received length: %d, from: 0x%02x, to: 0x%02x, id: 0x%02x, header: 0x%02x, type: %s\n",
                  len, from, to, id, header,
                  get_message_type_string(get_message_type((char *)rf95_buf)));

            MessageType type = get_message_type((char *)rf95_buf);

            switch (type) {
                // This case depends on changes in soil_sensor_common on the message_changes branch
                // jhrg 6/25/23
                case data_message: {  // New data message with type indicator; Print received packet
                    print("Data: site: %s, %s\n", SITE_ID, data_message_to_string((data_message_t *)rf95_buf, /* pretty */ true));
                    print_rfm95_info();

                    // log reading to the SD card, not pretty-printed
                    const char *buf = data_message_to_string((data_message_t *)rf95_buf, false);
                    log_data(FILE_NAME, buf);

                    char text[DATA_LINE_CHARS];
                    tft_get_data_line((data_message_t *)rf95_buf, real_time_clock.now().minute(), real_time_clock.now().second(), text);
                    tft_display_data(text);

                    break;
                }

                case text: {
                    print("Got: %s\n", text_message_to_string((text_t *)rf95_buf, true /*pretty*/));

                    print_rfm95_info();

                    log_data(FILE_NAME, text_message_to_string((text_t *)rf95_buf, false /*pretty*/));
                    break;
                }

#if SUPPORT_JOIN
                case join_request:
                    // extract the EUI. Record it and assign a byte node number.
                    break;
#endif

                case time_request: {
                    print("Time request: %s\n", time_request_to_string((time_request_t *)rf95_buf, /* pretty */ true));
                    print_rfm95_info();

                    uint8_t from;
                    parse_time_request((time_request_t *)rf95_buf, &from);

                    char text[DATA_LINE_CHARS];
                    tft_time_request((time_request_t *)rf95_buf, real_time_clock.now().minute(), real_time_clock.now().second(), text);
                    tft_display_data(text);

                    // log time request to the SD card, not pretty-printed
                    const char *buf = time_request_to_string((time_request_t *)rf95_buf, false);
                    log_data(FILE_NAME, buf);

                    // now send the reply   
                    time_response_t tr;
                    build_time_response(&tr, MAIN_NODE_ADDRESS, real_time_clock.now().unixtime());
                    if (send_response(from, (uint8_t *)&tr, sizeof(time_response_t))) {
                        memset(text, 0, sizeof(text));
                        snprintf(text, sizeof(text), "... response ack.");
                        tft_display_data(text);
                    }
                    else {
                        memset(text, 0, sizeof(text));
                        snprintf(text, sizeof(text), "... no ack.");
                        tft_display_data(text);
                    }

                    break;
                }

                default:
                    print("Got unrecognized message. Bytes: ");
                    for (int i = 0; i < len; ++i) {
                        Serial.print(rf95_buf[i], 16);
                        Serial.print(", ");
                    }
                    print("\n");
            }
        }

        status_off();
    }
}
#endif  // PIO_UNIT_TESTING