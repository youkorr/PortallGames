FROM portall-games:1.0-catalogue4
WORKDIR /opt/pg
COPY --chmod=644 vita3k_libretro.so /opt/pg/pad/vita3k_libretro.so
COPY --chmod=644 bios.py resources.py diagnostic.py app.py strings.txt test_platforms.py /opt/pg/
RUN set -e; for core in vita3k xemu mednafen_saturn; do timeout -k 2 20 python3 -B probe.py "$core"; done; \
    python3 -B -m unittest test_platforms test_resources test_salon test_team
LABEL org.portall.catalogue4.fix="bios-vita1"
