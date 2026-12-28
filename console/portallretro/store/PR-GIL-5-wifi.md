Wi-Fi through the C6 no longer sleeps between two packets. It is what the launcher already does for the ESP32-S31's own radio, now for the boards with a C6 too.

**What happens on 0.53.0**

The C6 starts Wi-Fi in modem sleep, and only the ESP32-S31 takes it out of it (`wifi_ps_apply`). On the other boards the radio goes off 50 ms after the last packet, and what comes next waits at the access point for a beacon: the first packet after a pause, a new connection or a picture that was asked for comes about 100 ms late, more when a beacon is lost. DevLink `net` shows it as `power save 1`.

**What changes**

- `lx_net` takes the C6 out of modem sleep once it knows its firmware, and again after each Wi-Fi restart.
- Bluetooth on the C6 needs that sleep, esp_wifi aborts without it: `lx_net_bt_on(true)` now also comes before the C6's controller starts, for the Bluedroid host and for NimBLE. The start is refused if the C6 did not take the sleep. After an app the controller is only switched off, not freed, so the sleep then stays until the board restarts, as on 0.53.0. With a USB dongle the C6's Bluetooth is not used and nothing sleeps.
- C6 firmware before 2.5.2 starts its Bluetooth by itself, and one that does not tell its version may. So anything before 2.6 is left as it starts, and so is the 3.5" on esp_hosted 1.4.

The radio stays on between two packets, so an idle board draws a little more. That matters on a battery; tell me if you would rather have it only while an app uses the network.

**Tested**

- @@VEILLE@@
- Latency measured with other firmware (ESPHome) on a Waveshare 7B and a Guition 10.1", C6 on 3.1.0: ping 4 to 5 ms without the sleep, 256 ms with it. The throughput was the same, so this is about latency, not speed.
- On a PC, the two real functions against a simulated C6 that aborts as esp_wifi does: eleven firmware versions, a C6 that refuses the sleep, and 3000 Bluetooth starts while Wi-Fi restarts (no abort; 526 without the lock).
- This branch alone builds for every board: [the four images](https://github.com/youkorr/ESP32_P4_Launcher/actions/runs/52211638229).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01TUymkKUisR6ULg2D425VJu
