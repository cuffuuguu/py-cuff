"""Entry for the isolated interpreter distributed with the Windows installer."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launcher import main

main()
