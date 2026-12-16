FROM portall-games:0.1.0
USER root
COPY core.deb /tmp/core.deb
RUN echo "ce1c9c85bc3c46c8547ece3bb988c53059e72ab3458bbecfaa87474070987fd4  /tmp/core.deb" | sha256sum -c - && dpkg-deb -x /tmp/core.deb /
WORKDIR /app
COPY nes.py Comete.nes /app/
RUN chmod 444 nes.py Comete.nes
USER 65534:65534
ENTRYPOINT ["python","-Bu","/app/nes.py"]
