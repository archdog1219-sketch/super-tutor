"""An app opened from Finder gets a bare PATH; the server must still find the student's command-line tools."""

import os
import shutil

from supertutor.shellpath import add_user_bin_dirs

BARE = "/usr/bin:/bin:/usr/sbin:/sbin"


def make_tool(folder, name):
    folder.mkdir(parents=True)
    tool = folder / name
    tool.write_text("#!/bin/sh\n")
    tool.chmod(0o755)
    return tool


def test_finds_claude_installed_in_the_home_folder_from_a_finder_path(tmp_path):
    tool = make_tool(tmp_path / ".local" / "bin", "claude")
    env = {"PATH": BARE}
    add_user_bin_dirs(env, tmp_path)
    assert shutil.which("claude", path=env["PATH"]) == str(tool)


def test_keeps_the_existing_order_and_does_not_repeat_folders(tmp_path):
    local = tmp_path / ".local" / "bin"
    local.mkdir(parents=True)
    env = {"PATH": f"/first{os.pathsep}{local}"}
    add_user_bin_dirs(env, tmp_path)
    add_user_bin_dirs(env, tmp_path)
    parts = env["PATH"].split(os.pathsep)
    assert parts[:2] == ["/first", str(local)]
    assert len(parts) == len(set(parts))


def test_skips_folders_that_do_not_exist(tmp_path):
    env = {"PATH": BARE}
    add_user_bin_dirs(env, tmp_path)
    assert str(tmp_path / ".local" / "bin") not in env["PATH"]


def test_finds_tools_installed_by_node_version_and_package_managers(tmp_path):
    folders = [".bun/bin", ".volta/bin", "Library/pnpm", ".nvm/versions/node/v22.1.0/bin"]
    for folder in folders:
        (tmp_path / folder).mkdir(parents=True)
    env = {"PATH": BARE}
    add_user_bin_dirs(env, tmp_path)
    parts = env["PATH"].split(os.pathsep)
    assert [f for f in folders if str(tmp_path / f) not in parts] == []


def test_prefers_the_newest_node_version(tmp_path):
    for version in ("v9.9.0", "v22.1.0", "v18.0.0"):
        (tmp_path / ".nvm" / "versions" / "node" / version / "bin").mkdir(parents=True)
    env = {"PATH": BARE}
    add_user_bin_dirs(env, tmp_path)
    found = [p.split(os.sep)[-2] for p in env["PATH"].split(os.pathsep) if ".nvm" in p]
    assert found == ["v22.1.0", "v18.0.0", "v9.9.0"]
