"""
April Browser — Entry Point
A secure, fast, and customizable Python-based web browser.

Usage:
    python main.py [--safe-mode]
"""
import sys


def main():
    from april.app import AprilApp
    app = AprilApp(sys.argv)
    sys.exit(app.run())


if __name__ == "__main__":
    main()
