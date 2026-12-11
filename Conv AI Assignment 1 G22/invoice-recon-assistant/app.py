"""Entry point for the Streamlit UI:  streamlit run app.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from recon_assistant.ui.streamlit_app import main  # noqa: E402

main()
