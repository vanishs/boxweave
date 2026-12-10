"""Private temporary Git repositories for offline CI regression fixtures.

No source repository, user configuration, network, or GitHub state is changed.
"""
from pathlib import Path
import subprocess
import tempfile


def new_repo(test, *, name="Fixture", email="fixture@example.invalid"):
    temp = tempfile.TemporaryDirectory(prefix="boxweave-ci-test-")
    test.addCleanup(temp.cleanup)
    root = Path(temp.name)
    subprocess.run(["git", "init", "-q", "--template="], cwd=root, check=True)
    # Test commits should not depend on a developer's signing or hook setup.
    # These local settings apply only to the newly created temporary repo.
    hooks = root / ".git" / "fixture-hooks"
    hooks.mkdir()
    for key, value in (("user.name", name), ("user.email", email),
                       ("commit.gpgsign", "false"), ("core.hooksPath", str(hooks))):
        subprocess.run(["git", "config", "--local", key, value], cwd=root, check=True)
    return root
