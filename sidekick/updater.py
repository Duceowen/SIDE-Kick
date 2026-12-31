"""Checks GitHub for a newer release and installs it over the plugin folder."""
import os
import re
import zipfile

import timeout_session  # type: ignore
from config import user_agent  # type: ignore

from .log import logger

GITHUB_REPO = "Duceowen/SIDE-Kick"

# Files from older versions. Updates unzip over the folder, so these would otherwise stay behind.
RETIRED_FILES = (
    'version.txt', 'exact_route.json',
    'sidekick/AutoCompleter.py', 'sidekick/PlaceHolder.py', 'sidekick/exact_plotter.py', 'sidekick/sidekick.py',
    'sidekick/ui_helpers.py', 'sidekick/windows.py',
    'sidekick/ui/message_dialog.py', 'sidekick/ui/widget_styler.py', 'sidekick/ui/window_manager.py',
)


def remove_retired_files(plugin_dir):
    for name in RETIRED_FILES:
        path = os.path.join(plugin_dir, *name.split('/'))
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError as e:
            logger.debug(f"Could not remove old file {path}: {e}")


def _version_key(version):
    return [int(n) for n in re.findall(r'\d+', version)]


def _get(url, timeout):
    session = timeout_session.new_session()
    session.headers['User-Agent'] = user_agent + ' Side-Kick'
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response


def plain_notes(body):
    """Release notes as plain text for the update window, without the install steps."""
    lines, skipping = [], False
    for line in body.splitlines():
        heading = re.match(r'#+\s+(.+?)\s*#*$', line)
        if heading:
            skipping = heading[1].lower().startswith('install')
            line = heading[1]
        if skipping:
            continue
        line = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', line)            # pictures
        line = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', line)       # links keep their text
        line = re.sub(r'^(\s*)[-*]\s+', '\\1\u2022 ', line)
        lines.append(re.sub(r'\*\*|`', '', line).rstrip())
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


class Update:
    """A release newer than the installed version."""

    def __init__(self, version, changelog, plugin_dir):
        self.version = version
        self.changelog = changelog
        self.plugin_dir = plugin_dir

    def install(self):
        """Download the release zip and unzip it over the plugin. Raises on failure."""
        # Release tag is the version ("2.1.0"); the zip is Side-Kick_210.zip
        zip_name = f"Side-Kick_{self.version.replace('.', '')}.zip"
        zip_path = os.path.join(self.plugin_dir, zip_name)
        url = f'https://github.com/{GITHUB_REPO}/releases/download/{self.version}/{zip_name}'
        logger.info(f"Side-Kick update: fetching {url}")
        try:
            with open(zip_path, 'wb') as fh:
                fh.write(_get(url, 60).content)
            with zipfile.ZipFile(zip_path) as archive:
                archive.extractall(self.plugin_dir)
        finally:
            if os.path.exists(zip_path):
                os.remove(zip_path)
        logger.info("Side-Kick update installed")


def find_update(installed_version, plugin_dir):
    """Return an Update if GitHub has a newer release, else None. Blocking."""
    release = _get(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest", 10).json()
    version = (release.get('tag_name') or '').lstrip('vV').strip()
    if _version_key(version) > _version_key(installed_version):
        return Update(version, plain_notes(release.get('body') or ''), plugin_dir)
    return None
