---
name: release-course-folder
description: Use when a new release of the app has been published, or the user asks to update the course folder, workshop folder, command lines, README or user guide copy to a new version.
---

# Update the course folder after a release

The course folder is a shared folder on the user's laptop that students install
from. Stale version numbers there send them to old, broken versions, so a release
is not finished until this folder matches it.

## Where the folder is

The folder path is personal and is not in this repo. Read it from the project
memory file `release-doc-updates` (it also logs past updates). No project memory
(for example a thread running on the laptop)? Ask the user for the path. Never
write the path into the repo.

The folder holds: `command_lines.txt`, `command_lines_MAC.txt`, `README.txt`,
`README.docx`, and `The Great IHC Leap Forward - User guide (vX).pdf` + `.docx`.

## Steps

1. **Check the release is complete.** `gh api repos/mbel-tech/the-great-IHC-leap-forward/releases/tags/vX`
   must list both installers (`Setup-X.exe` and the `-mac.dmg`). Not there yet:
   check the Windows/macOS package workflow runs (one run per workflow, from the
   `release` event or the tag `push`, does the upload; the other is cancelled,
   which is normal), wait, and
   do nothing to the folder until both are attached.
2. **Back up first.** Copy the folder's current files into project files
   (`/mnt/project-files/workshop/course-folder/backup-laptop-before-vX/`). Check the copy (sizes match)
   before changing anything.
3. **Text files.** In `command_lines.txt`, `command_lines_MAC.txt` and `README.txt`
   replace the old version (`2.16`, `v2.16`, `ihc-v2.16.zip`,
   `the-great-IHC-leap-forward-2.16`, installer names) with the new one. Edit
   bytes (`sed -i` or Python in binary mode) so CRLF line endings stay. Then grep
   for the old number and read each hit: none should be a version.
4. **README.docx.** Unzip, replace the version in `word/document.xml` (it can be
   split across runs: check with grep after), zip back with the same entries.
5. **User guide.** Work in a worktree of the tag
   (`git worktree add /tmp/guide-vX vX`) so your branch is untouched. Rebuild only
   if `git diff vPREV vX -- docs/guides` is not empty, where vPREV is the newest
   `workshop/course-folder/v*/` folder in project files; else copy that folder's
   guide files under the new names.
   - Word: `pandoc docs/guides/user-guide.md --resource-path=docs/guides -o "The Great IHC Leap Forward - User guide (vX).docx"`
   - PDF: `pandoc docs/guides/user-guide.md --resource-path=docs/guides --standalone --embed-resources --css .claude/skills/release-course-folder/guide.css -o guide.html`,
     strip pandoc's column widths (`sed -i -E 's/<col [^>]*>//g' guide.html`), then `node .claude/skills/release-course-folder/guide_pdf.js guide.html "The Great IHC Leap Forward - User guide (vX).pdf"`.
   - Look at two or three rendered pages before shipping.
6. **Stage and write.** Put the new files in project files
   `workshop/course-folder/vX/`, then write them to the laptop folder. The laptop
   link drops between turns: reconnect each time (in a project thread,
   `connect_device` with purpose `write`). Writes from project files can
   land a stale copy: read each file back from the laptop and compare.
7. **Leave old guides alone.** Older `User guide (v…)` files in the folder are the
   user's to delete. List them in your reply; don't delete them.
8. **Record it.** Add one line to the `releases` memory file: version, tag,
   installers time, folder updated time, backup folder name.

## Common mistakes

| Mistake | Instead |
|---|---|
| Updating before the installers are attached | Step 1 first; links would point at nothing |
| Backing up only on the laptop | Backup goes to project files, which outlive the laptop link |
| Regenerating the guide with another project's docs skill | Use the pandoc recipe above |
| Trusting the write | Read back from the laptop and compare |
