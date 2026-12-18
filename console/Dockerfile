FROM debian:13-slim
WORKDIR /opt/pg
COPY . .
RUN sh deps.sh && python3 -B cores.py inputs . && sh adapters.sh \
    && apt-get purge -y --auto-remove gcc libc6-dev \
    && chmod -R a+rX /opt/pg && chmod a+rx /opt \
    && rm -rf inputs /var/lib/apt/lists/*
ENV HOME=/tmp/player XDG_RUNTIME_DIR=/tmp/runtime LP_NUM_THREADS=2 LANG=C.UTF-8
USER 99:100
ENTRYPOINT ["python3","-Bu","/opt/pg/app.py"]
