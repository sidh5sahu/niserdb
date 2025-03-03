# Scripts

## sync_DATABASE.sh

- Script to sync data to local computer from backup server. Only working in NISER network.
- It requires `rsync` to be installed on the local computer.
- Has functionality to fetch snapshots of the database.
- `./sync_DATABASE.sh --help`
```
Usage: ./sync_DATABASE.sh [--dry-run] [--delete] [--help] [--snapshots]
  --dryRun dry run the sync process and print log
  --delete deletes the local files that are not in backup
  --snapshots fetch a specific snapshot from the backup server
```
## get_db_summary.sh

- Helper scripts to print the database summary, containing table names and row counts.

## get_filecounts.sh

- Helper scripts to print the directory name, file+folder count and directory size.
