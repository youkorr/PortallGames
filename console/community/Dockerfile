ARG BASE=debian:13-slim
FROM ${BASE} AS runtime
USER root
WORKDIR /opt/pg
COPY inputs/virtualgl.* /tmp/
RUN set -eu; export DEBIAN_FRONTEND=noninteractive; \
    apt-get -o Acquire::Retries=3 update --error-on=any; \
    if [ -f /tmp/virtualgl.deb ]; then \
      echo 'df3f7788ce41b182a47c0d298e5cd6d2d63579522cb41825970b7726e825485e  /tmp/virtualgl.deb' | sha256sum -c -; \
      printf '%s\n' 'path-exclude=/usr/share/libretro/assets/wallpapers/*' 'path-exclude=/usr/share/fonts/truetype/noto/*' >/etc/dpkg/dpkg.cfg.d/pg; \
      apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
        python3-pil ca-certificates xvfb libxtst6 libgl1-mesa-dri libglx-mesa0 \
        fonts-dejavu-core retroarch libretro-core-info libretro-nestopia libretro-gambatte \
        libretro-mgba libretro-bsnes-mercury-performance libretro-desmume libegl-mesa0 libxv1 libglu1-mesa libegl1 \
        libusb-1.0-0 libcurl4t64 libgomp1 libxi6 libudev1 libepoxy0 libsamplerate0 libvulkan1 libopengl0 liblz4-1 libfontconfig1; \
      dpkg-deb -x /tmp/virtualgl.deb /; ldconfig; \
    fi; \
    test -x /opt/VirtualGL/bin/vglrun; \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends fonts-noto-cjk libvulkan1 mesa-vulkan-drivers; \
    test -s /usr/share/vulkan/icd.d/intel_icd.json; \
    rm -rf /var/lib/apt/lists/* /tmp/virtualgl.*
FROM runtime AS compile
RUN apt-get -o Acquire::Retries=3 update --error-on=any && apt-get -o Acquire::Retries=3 install -y --no-install-recommends gcc libc6-dev
COPY inputs/ inputs/
COPY adapters.sh pad.c cores.py install.py library.py resources.py bios.py ./
RUN set -eu; python3 -B install.py; sh adapters.sh; mkdir -p /stage/pad; \
    for core in vita3k xemu xenia_edge; do \
      cp "${core}_libretro.so" /stage/; cp "pad/${core}_libretro.so" /stage/pad/; \
    done; \
    if [ ! -f inputs/catalogue3 ]; then \
      mkdir -p /stage/system; cp -a pad /stage/; cp -a system/dolphin-emu system/pcsx2 /stage/system/; \
      if [ -f inputs/assets.zip ]; then cp -a system/PPSSPP /stage/system/; cp *_libretro.so /stage/; else cp play_libretro.so /stage/; fi; \
    fi; \
    chmod -R a+rX /stage
FROM runtime
LABEL org.portall.owner="community-04"
COPY --from=compile /stage/ ./
COPY --chmod=644 *.py strings.txt Comete.nes icon.png ./
RUN chmod 755 /opt /opt/pg && test -s system/PPSSPP/ppge_atlas.zim
ENV HOME=/tmp/player XDG_RUNTIME_DIR=/tmp/runtime LP_NUM_THREADS=2 LANG=C.UTF-8 PG_RENDER=cpu PG_FPS=60 PG_LANG=en
USER 99:100
ENTRYPOINT ["python3","-Bu","/opt/pg/salon.py"]
