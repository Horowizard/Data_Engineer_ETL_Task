"""
Run the full weather pipeline and regenerate dashboard.html.

Use this when you want one command that fetches new data, analyzes it, and then
updates the static dashboard file.
"""

from main import main as run_pipeline
from update_dashboard import main as update_dashboard


def main():
    run_pipeline()
    update_dashboard()


if __name__ == "__main__":
    main()
