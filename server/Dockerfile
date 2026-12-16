FROM python:3.12-slim
COPY *.whl /tmp/
RUN pip install --no-index --no-cache-dir /tmp/*.whl
COPY server.py /app/
RUN chmod 444 /app/server.py
USER 65534:65534
ENTRYPOINT ["python","-u","/app/server.py"]
