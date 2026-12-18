FROM portall-games:1.0-catalogue3 AS catalogue
FROM catalogue
COPY --from=catalogue /opt/pg/pad/play_libretro.so /opt/pg/pad/pg-play-input.so
COPY play_libretro.so /opt/pg/pad/play_libretro.so
COPY ps2card.py test_play_pal.py /opt/pg/
RUN timeout -k 3 55 python3 -Bu /opt/pg/test_play_pal.py
LABEL org.portall.play.pal="1"
