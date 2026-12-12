"""Run the original plotting script in a fresh external directory."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from verify import FIGURE, RELEASE, check, verify


def render(output):
    output = output.resolve()
    check(not output.is_relative_to(RELEASE), "Choose an external directory")
    verify()
    output.mkdir(parents=True, exist_ok=False)
    for name in ("plot_figS2.py", "threshold_plot_data.csv", "fixed_sample_plot_data.csv"):
        shutil.copyfile(FIGURE / name, output / name)
    subprocess.run([sys.executable, "-B", "plot_figS2.py"], cwd=output, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    render(parser.parse_args().output)
