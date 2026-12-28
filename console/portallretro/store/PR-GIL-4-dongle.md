One fix for USB Bluetooth dongles: a dongle lost while the Bluetooth stack starts no longer blocks Bluetooth and DevLink until the next restart.

**What happens on 0.53.0**

Bluedroid asks the dongle some thirty questions when it starts. It waits for each answer without a time limit, and only a Command Complete event ends the wait. If the dongle is unplugged, restarts by itself or goes silent at that moment, the `lx_bt` task waits for good, and so does everything that asks that task something: Settings → Bluetooth and the Bluetooth commands of DevLink. I met it on a test build, with an ESP32 used as a dongle that restarted by itself during the start: the board had to be restarted too.

The transport already refuses the commands sent after a loss, which is enough while the stack runs. It did nothing for the command that was waiting, and a refusal is not an answer for Bluedroid's start.

**What changes**

- The transport keeps the commands that have no answer yet. When the dongle is lost, they are answered on the spot: refused as before while the stack runs, "done" while it starts, so that the start ends and the stack stops right after.
- No answer for 5 s during the start counts as lost.
- The dongle is opened again only once the stack has stopped. Before, it was opened after 3 s at most, sometimes under a stack that was still stopping and then closed it.
- After three lost starts in a row, the dongle is left alone until it is plugged in again, and Settings → Bluetooth says "The dongle stops while Bluetooth starts on it: unplug it and plug it in again".

Nothing changes for a dongle that answers.

**Tested**

- On my Waveshare 7B, with test builds of 0.52.0 and an ESP32 dongle (M5Stack Atom Lite): without the fix, DevLink no longer answered after a loss. With a first version of it, the dongle had been lost twice since power-on, it was back and DevLink answered. The version here has met a failing dongle on a PC only.
- On a PC, the real code of `lx_bt.c` and `lx_bt_usb.c` with a simulated dongle and Bluedroid's waiting rules: unplugged, restarted or silent at eight different moments of the start, and later while the stack runs. When Bluedroid was already asking its questions, 0.53.0 stays blocked for good; this version answers DevLink and starts Bluetooth again. A dongle that is already silent before that is tried again later, as on 0.53.0.
- This branch alone builds for every board: [the four images](https://github.com/youkorr/ESP32_P4_Launcher/actions/runs/52211638229). The ESP32-S31 has its Bluetooth inside, so nothing changes there.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01TUymkKUisR6ULg2D425VJu
