// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "radio.h"

#include "esp_gap_bt_api.h"

/* Bluedroid offers no setting for the sound's rate. Its encoder asks this function which bitpools the speaker takes and
 * stays under the highest; the speaker follows by itself, every SBC frame says its bitpool. Linked with --wrap. */
struct SbcRange {                                // tA2D_SBC_CIE, whose header is Bluedroid's own
  uint8_t samp_freq, ch_mode, block_len, num_subbands, alloc_mthd, max_bitpool, min_bitpool;
};
extern "C" {
bool __real_bta_av_co_audio_get_sbc_config(SbcRange *range, uint16_t *mtu);
bool __wrap_bta_av_co_audio_get_sbc_config(SbcRange *range, uint16_t *mtu);
void btc_a2dp_source_encoder_update(void);
}

static volatile uint8_t g_most;
bool __wrap_bta_av_co_audio_get_sbc_config(SbcRange *range, uint16_t *mtu) {
  const bool sbc = __real_bta_av_co_audio_get_sbc_config(range, mtu);
  const uint8_t most = g_most;
  if (most != 0 && most < range->max_bitpool)
    range->max_bitpool = most > range->min_bitpool ? most : range->min_bitpool;
  return sbc;
}

namespace esphome {
namespace usb_bluetooth {

void radio_bitpool(uint8_t most, bool playing) {
  g_most = most;
  if (playing)
    btc_a2dp_source_encoder_update();
}

bool radio_packets(const uint8_t *addr, uint8_t mbit) {
  // DM1 and DH1 always; then what is not allowed is said by the bits of the 2 or 3 Mbit/s packets.
  const uint16_t types = mbit == 3 ? 0x111A : mbit == 2 ? 0x221C : 0xCC18;
  esp_bd_addr_t to;
  std::memcpy(to, addr, sizeof to);
  return esp_bt_gap_set_acl_pkt_types(to, types) == ESP_OK;
}

bool radio_avoid(uint8_t wifi_channel, uint8_t mhz) {
  esp_bt_gap_afh_channels map;
  radio_map(wifi_channel, mhz, map);
  return esp_bt_gap_set_afh_channels(map) == ESP_OK;
}

}  // namespace usb_bluetooth
}  // namespace esphome
