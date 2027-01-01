#!/usr/bin/env python3
import argparse
from pathlib import Path
from phk110lib import checksums

parser = argparse.ArgumentParser(description="Write checksums for local build outputs only")
parser.add_argument("directory", type=Path)
checksums(parser.parse_args().directory)
