Three fixes for the Bluetooth speaker on a USB dongle, one commit each. The last one also covers Classic controllers.

**What changes**

- **A speaker picked while another one is connected is called.** The launcher ignored the end of the first link, because that speaker was no longer the chosen one. It went on believing that a speaker was connected: the new one was never called, and the sound came out nowhere. To see it on 0.53.0: play something on speaker A, then Scan and pick speaker B in Settings → Bluetooth.
- **The saved speaker is called as soon as Bluedroid's A2DP service is up.** The first request came too early and was refused ("connect request failed" in the log), so the speaker was only called 10 s later. The first call now waits for `ESP_A2D_PROF_STATE_EVT`.
- **A refused key is dropped.** Pair the same dongle with the speaker on another board or a PC, then bring the dongle back: the speaker refuses the old key (0x05), and Bluedroid keeps calling with it for good. Only "Forget speaker" helped. The launcher now drops a key that the other end refused, and the next call pairs again. A key that still works is never touched.
- **A failed call says what the other end did**, for example "The speaker refused the key (0x05): pairing mode, Scan, pick it again" or "The speaker answered, then hung up (0x13)". "speaker not found: is it on?" stays for a speaker that does not answer.

**Tested**

- On my Waveshare 7B, with test builds of 0.52.0: "connect request failed" came up there at the start, which is how I found the second one. With its fix the speaker connects, with a TP-Link UB500 and with an ESP32 dongle.
- The other two come from reading the code. I reproduced them on a PC only, not yet with two speakers or a second board.
- On a PC, the real `lx_bt_speaker.c` with a simulated Bluedroid, dongle and speakers, in 13 situations: 0.53.0 fails in the cases above, this version passes them all. In that simulation the first call leaves 1.3 s after the start, 10.6 s with 0.53.0.
- This branch alone builds for every board: [the four images](https://github.com/youkorr/ESP32_P4_Launcher/actions/runs/52211638229). **Not run on an ESP32-S31**: there the first two fixes apply, and a failed call still reads "speaker not found".

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01TUymkKUisR6ULg2D425VJu
