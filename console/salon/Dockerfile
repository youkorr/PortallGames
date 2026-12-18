ARG BASE=portall-games:1.0-catalogue1
FROM ${BASE}
WORKDIR /opt/pg
LABEL org.portall.owner="salon-02"
COPY --chmod=644 *.py ./
USER 99:100
ENTRYPOINT ["python3","-Bu","/opt/pg/salon.py"]
