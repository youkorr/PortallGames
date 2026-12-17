#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
trap 'echo "Portall erreur ligne $LINENO" >/dev/ttyS0' ERR
echo 'Portall installation Debian' >/dev/ttyS0
apt-get -o Acquire::Retries=4 update --error-on=any
apt-get -o Acquire::Retries=4 install -y --no-install-recommends xserver-xorg-core xserver-xorg-input-libinput x11-xserver-utils xauth libgl1-mesa-dri libglx-mesa0 libegl-mesa0 mesa-utils retroarch retroarch-assets libretro-core-info libretro-nestopia python3 kmod acpid
id player >/dev/null 2>&1 || useradd -m -G video,render,input player
home=/home/player
install -d -o player -g player "$home/roms" "$home/.config/retroarch"
# EMBED
cat >"$home/.config/retroarch/retroarch.cfg" <<'CFG'
config_save_on_exit = "false"
menu_driver = "rgui"
video_driver = "gl"
video_fullscreen = "true"
video_windowed_fullscreen = "true"
audio_enable = "false"
input_driver = "x"
input_joypad_driver = "udev"
input_autodetect_enable = "false"
input_player1_joypad_index = "0"
input_player1_a_btn = "0"
input_player1_b_btn = "1"
input_player1_x_btn = "2"
input_player1_y_btn = "3"
input_player1_select_btn = "6"
input_player1_start_btn = "7"
input_player1_l_btn = "4"
input_player1_r_btn = "5"
input_player1_l2_axis = "+2"
input_player1_r2_axis = "+5"
input_player1_l3_btn = "9"
input_player1_r3_btn = "10"
input_player1_up_btn = "h0up"
input_player1_down_btn = "h0down"
input_player1_left_btn = "h0left"
input_player1_right_btn = "h0right"
input_player1_l_x_plus_axis = "+0"
input_player1_l_x_minus_axis = "-0"
input_player1_l_y_plus_axis = "+1"
input_player1_l_y_minus_axis = "-1"
input_player1_r_x_plus_axis = "+3"
input_player1_r_x_minus_axis = "-3"
input_player1_r_y_plus_axis = "+4"
input_player1_r_y_minus_axis = "-4"
input_player1_analog_dpad_mode = "1"
input_menu_toggle_gamepad_combo = "3"
rgui_browser_directory = "/home/player/roms"
libretro_directory = "/usr/lib/x86_64-linux-gnu/libretro"
libretro_info_path = "/usr/share/libretro/info"
menu_show_load_core = "true"
CFG
chown -R player:player "$home/.config" "$home/roms"
cat >/usr/local/bin/pg-display <<'DISPLAY'
#!/bin/bash
set -eu
export DISPLAY=:0 XAUTHORITY=/run/pg-xauth
touch "$XAUTHORITY"
xauth -f "$XAUTHORITY" add :0 . "$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
chown player:player "$XAUTHORITY"
chmod 600 "$XAUTHORITY"
/usr/lib/xorg/Xorg :0 vt7 -noreset -nolisten tcp -auth "$XAUTHORITY" -s 0 &
xp=$!
for i in {1..40}; do xrandr --current >/dev/null 2>&1 && break; sleep .5; done
xrandr --output Virtual-1 --mode 1024x600 || true
xset -dpms || true
export HOME=/home/player
if ! runuser -u player -- glxinfo -B > /tmp/pg-gl 2>&1 || ! grep -q 'OpenGL renderer' /tmp/pg-gl; then
  export LIBGL_ALWAYS_SOFTWARE=1
  runuser -u player -- glxinfo -B >/tmp/pg-gl 2>&1 || true
fi
cat /tmp/pg-gl
cd "$HOME"
while kill -0 "$xp" 2>/dev/null; do
  echo 'Portall RetroArch'
  begin=$SECONDS
  if ! runuser -u player -- /usr/bin/retroarch --verbose --menu --config "$HOME/.config/retroarch/retroarch.cfg"; then
    export LIBGL_ALWAYS_SOFTWARE=1
  fi
  if (( SECONDS-begin < 4 )); then sleep 10; else sleep 1; fi
done
DISPLAY
chmod +x /usr/local/bin/pg-display
cat >/etc/systemd/system/pg-display.service <<'UNIT'
[Unit]
After=systemd-user-sessions.service
[Service]
ExecStart=/usr/local/bin/pg-display
StandardOutput=tty
TTYPath=/dev/ttyS0
Restart=always
RestartSec=8
[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/systemd/system/pg-pad.service <<'UNIT'
[Unit]
After=systemd-modules-load.service
[Service]
ExecStart=/usr/bin/python3 -u /usr/local/bin/pg-pad.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
UNIT
modprobe virtio_console || true
systemctl daemon-reload
systemctl enable --now pg-pad pg-display
echo 'Portall services installés' >/dev/ttyS0
