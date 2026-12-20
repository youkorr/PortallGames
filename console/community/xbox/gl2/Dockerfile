ARG BASE=portall-games:1.0-consoles1-saturn1-xbox1
FROM $BASE
WORKDIR /opt/pg
COPY --chmod=644 retro.py test_xemu_gl.py ./
RUN python3 -B -m unittest test_xemu_gl test_discs test_saturn_hle test_resources test_salon test_team test_platforms
