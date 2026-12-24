"""The one logger for the plugin. EDMC sets it up under the plugin's folder name, so other names don't get logged."""
import logging
import os

from config import appname  # type: ignore

PLUGIN_NAME = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logger = logging.getLogger(f'{appname}.{PLUGIN_NAME}')
