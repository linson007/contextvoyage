"""Run the ContextVoyage CLI or stdio server."""

from depvoyage import __version__ as __version__
from depvoyage.engine import main

if __name__ == "__main__":
    main()
