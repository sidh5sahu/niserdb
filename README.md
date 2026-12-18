# NISER Tracker Local Database

## Description
This project is a database management system designed for CMS Outer Tracker Module
Assembly for processing and visualization of data.  It uses **Flask**, **SQLite3**,
and several tools for workflow management, data processing, and visualization.

- Supported on **Chromium-based browsers**

## Dependencies
- Python 3.10+
- Flask
- SQLAlchemy
- WTForms
- Matplotlib

For the full list, refer to `requirements.txt`.

## Installation
1. **Clone the Repository:**
 ```bash
   git clone --recurse-submodules https://gitlab.cern.ch/niser/module-production-db.git
```

1. **Navigate to the Project Directory:**
```bash
cd module-production-db
```

1. **Set Up Virtual Environment & Install Dependencies:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -r format_py4db/py4dbupload/requirements.txt
```

1. **For running Application in production:** follow <./services/README.md>

1. **For running the Application interactively**
```bash
source venv/bin/activate
source setup.sh
python3 app.py
```

## Workflow Editor

Use **Save** to record a workflow step. To open its viewer without saving,
follow **Corr. WF Viewer** in the breadcrumb.

## Potato Analysis Details

Potato links use the grader XML filename stem (without `.xml`) as the
identifier and remain internally mapped to the stored result. Click a grade
in the Potato, Noise Test Gipht, or Burnin viewer to inspect
that exact result. The module, test type, run type, and overall grade appear
above the metadata list, alongside FEHR and FEHL grades when available.
The **Workflow** link opens the exact Noise Test Gipht or Burnin entry.
For 2S results, the page also shows the stored measurement grades and
analysis values, hiding grades of A by default; the link above the table
switches between showing only non-A grades and showing all grades. Use
**?** beside a measurement to open its plots, or
**Open ROOT in JSROOT** beside the page heading to browse the full ROOT file.
These links appear when the corresponding ROOT file is available.

The Noise Test Gipht viewer uses `/workflow_viewer?workflow_name=Noise+Test+Gipht`.

**Full Reset** on the Potato viewer rebuilds `PotatoTable` from the grader XML
files, reusing the cached parse of unchanged files. The small **-f** button
beside it forces every file to be parsed again; use it only when you do not
trust the cached data.

## Latest Skeleton ROOT File

The newest skeleton-test ROOT file of a module can be fetched without logging
in, using the module name shown in the workflow viewers (for example
`2S_18_5_NIS-10011`):

```bash
wget http://127.0.0.1:8888/get_latest_skeleton_file/2S_18_5_NIS-10011
```

The module's newest valid Hybrid Gluing entry selects its skeleton, and that
skeleton's newest valid Skeleton Test entry with a stored ROOT file is served
from `DATABASE/UPLOADS/skeleton_test_resources/`. The redirect ends at
`/download_skeleton_test_file/<stored name>`, so the download keeps its stored
timestamped name (for example `Results_20260102_080000.123456.root`).

When no file can be served (unknown module, no valid Skeleton Test with a ROOT
file, or the file missing on disk), the request redirects to
`/get_latest_skeleton_file/<module>/404.txt`, which downloads a plain-text
`404.txt` stating the failure. That response is HTTP 200 on purpose: a plain
`wget` does not save the body of a 404 response.

## Database Synchronization
Refer to the script:
```bash
./scripts/sync_DATABASE.sh --help
```
---
For development instructions, refer to [DEVELOPERS.md](./DEVELOPERS.md).

## Contributors

[<img src=
"https://gitlab.cern.ch/assets/no_avatar-849f9c04a3a0d0cea2424ae97b27447dc64a7dbfae83c036c45b403392f0e8ba.png"
width="50" alt="sapradha" title="sapradha">](https://gitlab.cern.ch/sapradha/)
[<img src=
"https://gitlab.cern.ch/assets/no_avatar-849f9c04a3a0d0cea2424ae97b27447dc64a7dbfae83c036c45b403392f0e8ba.png"
width="50" alt="ssnehshu" title="ssnehshu">](https://gitlab.cern.ch/ssnehshu/)
[<img src=
"https://gitlab.cern.ch/assets/no_avatar-849f9c04a3a0d0cea2424ae97b27447dc64a7dbfae83c036c45b403392f0e8ba.png"
width="50" alt="dpandey" title="dpandey">](https://gitlab.cern.ch/dpandey/)
[<img src=
"https://avatars.githubusercontent.com/u/220870335"
 width="50" alt="Yogeshwaran" title="Yogeshwaran">](https://github.com/Yogi-Gitlab)
[<img src=
"https://gitlab.cern.ch/uploads/-/system/user/avatar/23451/avatar.png"
width="50" alt="kpal" title="kpal">](https://gitlab.cern.ch/kpal/)
[<img src=
"https://avatars.githubusercontent.com/u/286225897"
width="50" alt="Ttes3646" title="ttes3646">](https://github.com/tanishqnandurdikar-coder)
[<img src=
"https://avatars.githubusercontent.com/u/176689480"
 width="50" alt="Soumya_Ranjan" title="Soumya_Ranjan">](https://github.com/soumyaranjanmoharana2005)
