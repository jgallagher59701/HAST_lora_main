/**
 * Hardware-independent formatting of leaf-node messages into lines of text for
 * the TFT display (and the serial/SD logs). Kept apart from TFTDisplay.cc so it
 * doesn't depend on the Arduino core or the Adafruit display libraries and can
 * be built and unit-tested on the host (TASK-008).
 */

#include <stdio.h>

#include "TFTDisplay.h"
#include "data_packet.h"
#include "messages.h"

/**
 * @brief Write decoded packet values to display to 'text'
 */
void tft_get_data_line(const packet_t *data, unsigned int min, unsigned int sec, char text[DATA_LINE_CHARS]) {
    uint8_t node;
    uint32_t message;  // not used
    uint32_t time;     // not used
    uint16_t battery;
    uint16_t last_tx_duration;  // not used
    int16_t temp;
    uint16_t humidity;
    uint8_t status;

    parse_data_packet(data, &node, &message, &time, &battery, &last_tx_duration, &temp, &humidity, &status);

    // write the current line of text to the array 'text'
    snprintf((char *)text, DATA_LINE_CHARS, "%u %02u:%02u %3.1f %u %3.2f 0x%02x",
             node, min, sec, temp / 100.0, humidity / 100, battery / 100.0, (unsigned int)status);
}

/**
 * @brief Write decoded packet values to 'text'
 */
void tft_get_data_line(const data_message_t *data, unsigned int min, unsigned int sec, char text[DATA_LINE_CHARS]) {
    uint8_t node;
    uint32_t message;  // not used
    uint32_t time;     // not used
    uint16_t battery;
    uint16_t last_tx_duration;  // not used
    int16_t temp;
    uint16_t humidity;
    uint8_t status;

    parse_data_message(data, &node, &message, &time, &battery, &last_tx_duration, &temp, &humidity, &status);

    // write the current line of text to the array 'text'
    snprintf((char *)text, DATA_LINE_CHARS, "%u %02u:%02u %3.1f %u %3.2f !x%02x",
             node, min, sec, temp / 100.0, humidity / 100, battery / 100.0, (unsigned int)status);
}

/**
 * @brief Write decoded time request to 'text'
 */
void tft_time_request(const time_request_t *data, unsigned int min, unsigned int sec, char text[DATA_LINE_CHARS]) {
    uint8_t node;  // From

    parse_time_request(data, &node);

    // write the current line of text to the array 'text'
    snprintf((char *)text, DATA_LINE_CHARS, "Time request %u at %02u:%02u", node, min, sec);
}
