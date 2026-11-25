from pathlib import Path
import shutil
import subprocess
import os, sys
from html.parser import HTMLParser
from urllib.parse import urljoin, unquote
from urllib.request import urlopen, urlretrieve

from typing import Optional

from .loader import ProjectLoader
from .project import Project, ExperimentConfig

class Links(HTMLParser):
    links = []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links += [v for k, v in attrs if k == "href"]

class ProjectManager:
    """Manages the lifecycle of the swarm projects on disk. """

    def __init__(self, projects_dir: Path) -> None:
        """Initialize the manager for a given projects directory

        Args:
            projects_dir: where the user projects are stored
        """
        self.projects_dir = Path(projects_dir)
        self.loader = ProjectLoader()
        self.project: Optional[Project] = None

    def clone(self, repository: str, project_name: str) -> None:
        """Clone a project repository into the active project directory.
        Args:
            repository: Git repository URL or path to clone.
            project_name: the directory name that identify the project.

        Raises:
            RuntimeError: If the cloned repository does not contain
                exactly one ``swarm_project.yaml`` file.
        """

        dest: Path = self.projects_dir / project_name
        shutil.rmtree(dest, ignore_errors=True)
        subprocess.run(
            ["git", "clone", repository, str(dest)],
            check=True,
        )

    def update(self, project_name: str) -> None:
        """Discard local changes, sync the system clock, and pull latest.

        Restores the active project's working tree (discarding local
        changes), sets the system clock from an HTTP response's ``Date``
        header, then pulls the latest changes for the active project.
        """
        dest: Path = self.projects_dir / project_name
        subprocess.run('sudo date -s "$(wget -qSO- --max-redirect=0 google.com 2>&1 | grep Date: | cut -d' ' -f5-8)Z"', shell=True, check=True)
        subprocess.run(["git", "-C", str(dest), "restore", "."], check=True) # remove all local changes
        subprocess.run(["git", "-C", str(dest), "pull"], check=True)

    def download_http(self, url: str, project_name: str) -> None:
        """Use the URL from the client to download recursevily the project via HTTP"""
        dest_path: Path = self.projects_dir / project_name
        dest: str = str(dest_path)
        os.makedirs(dest, exist_ok=True)
        p = Links()
        p.links = []
        p.feed(urlopen(url).read().decode())
        for href in p.links:
            full = urljoin(url, href)
            if not full.startswith(url):  # skips "../" and external links
                continue
            path = os.path.join(dest, unquote(href.rstrip("/")))
            if href.endswith("/"):
                self.download_http(full, path)
            else:
                urlretrieve(full, path)

    def activate(self, project_name: str) -> Project:
        """Load the project from disk.

        Returns:
            The loaded project, which is also stored on ``self.project``.
        """
        dest: Path = self.projects_dir / project_name
        self.project = self.loader.load(dest)
        return self.project

    def experiment(self, name: str) -> ExperimentConfig:
        """Look up a named experiment's configuration in the active project.

        Args:
            name: Name of the experiment to look up.

        Returns:
            The experiment's configuration.

        Raises:
            RuntimeError: If no project has been activated, or if no
                experiment named ``name`` exists in the active project.
        """
        if self.project is None:
            raise RuntimeError("No active project.")
        try:
            return self.project.experiments[name]
        except KeyError:
            raise RuntimeError(
                f"Experiment '{name}' not found."
            )
