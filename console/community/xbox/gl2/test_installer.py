"""Rehearse the offline installer with a disposable Docker CLI stand-in."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[4] / "downloads/Portall-Xbox-GL2.sh"


class PrepareGL(unittest.TestCase):
    def run_script(self, mode, active=None):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            docker = root/"docker"
            docker.write_text(r"""#!/bin/bash
set -eu
base=portall-games:1.0-consoles1-saturn1-xbox1
target=$base-gl2
active=${ACTIVE:-$base}
echo "$*" >> calls
case "$1" in
    container)
        [[ "$2" == inspect && "$MODE" != absent ]] || exit 1
        if [[ "$4" == *Config.Image* ]]; then
            echo "$active"
        else
            echo sha256:parent
        fi ;;
    image)
        [[ "$2" == inspect ]]
        if [[ "$3" != -f ]]; then
            [[ "$3" == "$target" && ( -e built || "$MODE" == conflict ) ]]
            exit $?
        fi
        [[ "$MODE" != missing || "$5" != "$base" ]] || exit 1
        case "$4" in
            *org.portall.xbox.source*) echo 975b74ad0ae0fe4209e1ce31e2f55e6850d3efc41033eb278e09a1202f50bca6 ;;
            *org.portall.xbox.gl.parent*) echo sha256:parent ;;
            *org.portall.xbox.gl.source*) cat built ;;
            *Id*) if [[ "$5" == "$active" && "$active" != "$base" ]]; then echo sha256:parent
                  elif [[ "$5" == "$base" ]]; then echo sha256:parent
                  elif [[ -e built && "$MODE" != untagged ]]; then echo sha256:new
                  else exit 1; fi ;;
            *) exit 2 ;;
        esac ;;
    build)
        [[ "$*" == *"--network=none --pull=false"* && "$*" == *"-t $target -"* && "$MODE" != failure ]] || exit 2
        sha256sum | cut -d' ' -f1 > built ;;
    run)
        [[ "$*" == *"--pull=never"* && "$*" == *"--network none"* &&
           "$*" == *"--entrypoint timeout sha256:new "* && "$*" != *"--mount"* &&
           "$*" != *" -v "* && "$*" == *"test_xemu_gl.py"* && "$MODE" != badprobe ]] || exit 3 ;;
    *) exit 4 ;;
esac
""")
            docker.chmod(0o700)
            result = subprocess.run(["bash", str(SCRIPT)], text=True, capture_output=True,
                cwd=root, env=dict(os.environ, PATH=work+":"+os.environ["PATH"], MODE=mode,
                         **({"ACTIVE": active} if active else {})))
            calls = (root/"calls").read_text().splitlines()
            self.assertTrue(all(c.startswith(("container inspect ", "image inspect ",
                                             "build ", "run --rm --pull=never ")) for c in calls))
            if mode == "conflict":
                self.assertFalse(any(c.startswith("build ") for c in calls))
            return result

    def test_running(self):
        result = self.run_script("running")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("IMAGE OPENGL VALIDÉE • sha256:new", result.stdout)
        self.assertIn("Modifier", result.stdout)

    def test_no_instructions_after_failure(self):
        for mode in ("missing", "absent", "conflict", "failure", "untagged", "badprobe"):
            with self.subTest(mode=mode):
                result = self.run_script(mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("IMAGE OPENGL VALIDÉE", result.stdout)
                self.assertNotIn("Appliquer", result.stdout)
                self.assertIn("Conserve le référentiel", result.stderr)

    def test_from_gl1(self):
        result = self.run_script("running", "portall-games:1.0-consoles1-saturn1-xbox1-gl1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("IMAGE OPENGL VALIDÉE • sha256:new", result.stdout)
        self.assertIn("Retour possible en remettant portall-games:1.0-consoles1-saturn1-xbox1-gl1", result.stdout)

    def test_refuses_other_image(self):
        result = self.run_script("running", "portall-games:1.0-autre")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Autre version en service", result.stderr)
