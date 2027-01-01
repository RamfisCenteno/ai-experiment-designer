import subprocess
import sys
import unittest
from importlib.metadata import version


class TestCLI(unittest.TestCase):

    def test_version(self):
        result = subprocess.run(
            [sys.executable, "-m", "experiment_designer", "--version"],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout.strip(),
            f"experiment-designer {version('experiment-designer')}"
)

    def test_invalid_argument(self):
        result = subprocess.run(
            [sys.executable, "-m", "experiment_designer", "--invalid"],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 2)

    
    def test_help(self):
        result = subprocess.run(
            [sys.executable, "-m", "experiment_designer", "--help"],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0)
        self.assertIn("--help", result.stdout)
        self.assertIn("--version", result.stdout)

if __name__ == "__main__":
    unittest.main()