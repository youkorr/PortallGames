FROM portall-games:1.0-preview1
USER root
COPY virtualgl.deb /tmp/virtualgl.deb
RUN echo 'df3f7788ce41b182a47c0d298e5cd6d2d63579522cb41825970b7726e825485e  /tmp/virtualgl.deb' | sha256sum -c - \
    && apt-get -o Acquire::Retries=3 update --error-on=any \
    && DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
        libegl-mesa0 libgl1-mesa-dri libxtst6 libxv1 libglu1-mesa libegl1 \
    && dpkg-deb -x /tmp/virtualgl.deb / && ldconfig \
    && rm -rf /var/lib/apt/lists/* /tmp/virtualgl.deb
COPY --chmod=644 app.py retro.py smoke.py test_gpu.py /opt/pg/
USER 99:100
ENV PG_RENDER=intel PG_FPS=60
