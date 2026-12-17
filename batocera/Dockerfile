FROM portall-games:0.1.0
USER root
COPY bridge.py /app/bridge.py
RUN chmod 444 /app/bridge.py
USER 65534:65534
ENTRYPOINT ["python","-Bu","/app/bridge.py"]
LABEL net.unraid.docker.icon="https://raw.githubusercontent.com/youkorr/PortallGames/feature/batocera-video/client/icon.png"
