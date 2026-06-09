# Developers Guide

This document outlines the setup, database migration steps, git workflow, and deployment process for the **NISER Tracker Local Database** project.

## Folder Structure
```
module-production-db/
├─ DATABASE
│  ├─ DB/niser.db # SQLite Database
│  └─ UPLOADS/ # files uploaded by users
├─ config.py # Configuration
├─ app.py # Main app
├─ database_tables.py # SQLAlchemy Models
├─ migrations/ # Auto-generated DB migrations (Track in Git)
├─ scripts/ # commanly used scripts
├─ utilities/ # common methods used across the project
├─ templates/ # HTML templates for frontend
├─ requirements.txt # Dependencies
├─ README.md # Project Overview
└─ DEVELOPERS.md # This file
```

## Environment Setup

1. Clone the repository and set up the virtual environment:
```bash
git clone https://gitlab.cern.ch/niser/module-production-db.git
cd module-production-db
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```
## Git submodules

The project uses [git submodules](https://git-scm.com/docs/git-submodule) to manage external dependencies.

#### Cloning the repo (with submodules)
```bash
git clone --recurse-submodules https://gitlab.cern.ch/niser/module-production-db.git
```

If you already cloned without submodules:
```bash
git pull
git submodule update --init --recursive
```

#### Pulling latest changes
Whenever you pull from the main repo:
```bash
git pull --recurse-submodules
git submodule update --init --recursive
```

## Git Workflow

1. Create a new branch **feature_name** for new changes:
```bash
git checkout -b feature_name
```

1. After changes are made, commit changes to the **feature_name** branch:
```bash
black file1 file2 ...   # auto-format code
flake8 file1 file2 ...   # check code style, errors will be shown
git add file1 file2 ... # if adding new files
git commit -am "Describe your change here"
git push origin feature_name
```
- Use one commit for smallest unit of change.

1. Raise a **Merge Request**  to `master`.

## How to Sync local DB with Production DB?

Use this command:
```bash
./scripts/sync_DATABASE.sh --delete
```
To use different snapshots, use the `--snapshot` flag and select the snapshot you want to use.
```bash
./scripts/sync_DATABASE.sh --delete --snapshot
```
If you are unsure about the change you are making, use the `--dry-run` flag, see the changes that will be made.

## Updates

- To Update the project
```bash
git pull --recurse-submodules origin develop
./sync_DATABASE.sh --delete
flask db upgrade
```

- Restart the server

## Code Style Guide
All contributions must follow the same code style across editors.

### General Rules
- Use **spaces instead of tabs**.
- 1 tab = **4 spaces**.
- No trailing whitespaces at the end of lines.
- No empty lines at the end of files.

### Recommended Editor Settings
| Editor    | Settings                        |
|-----------|--------------------------------|
| Vim       | `expandtab`, `shiftwidth=4`, `tabstop=4`, `ai`, `si` |
| Emacs     | `(setq-default indent-tabs-mode nil tab-width 4)` |
| VSCode    | `"editor.insertSpaces": true`, `"editor.tabSize": 4` |
| PyCharm   | **Code Style → Python → Tabs → 4 spaces** |
| Sublime   | `"translate_tabs_to_spaces": true`, `"tab_size": 4` |

#### Check formatting before commit
Run
```bash
git diff --check
```
This will show
  - Trailing whitespace
  - Empty lines at the end

### Automatic Formatting with `.editorconfig`
To automatically enforce code style, this project includes an **`.editorconfig`** file.
Simply enable **EditorConfig** support in your editor, and it will automatically apply the correct settings.

### How to Install EditorConfig Plugin?
| Editor | Command                          |
|-------|----------------------------------|
| Vim    | `:PlugInstall editorconfig-vim` or `:packadd! editorconfig-vim` |
| Emacs  | `M-x package-install RET editorconfig` |
| VSCode | `ext install EditorConfig.EditorConfig (or search for EditorConfig in the Extensions Marketplace)` |
| PyCharm | Built-in |
| Sublime | Built-in |

## Troubleshooting
| Issue | Solution |
| --- | --- |
| DB Locked Error | Restart the app |
| Flask CLI Not Found | Activate the virtual environment |
| Column Missing After Upgrade | Check if fetched latest copy of DB from server |

## Best Practices
- Test DB changes doesn't break forms and visualization before pusing.
- Use **feature_name** branch  for new changes.
- Never **edit migration files manually** .

## Simple git guide

- <https://rogerdudler.github.io/git-guide/>

---
If you're unsure about any of these steps, reach out to the **maintainers**.
