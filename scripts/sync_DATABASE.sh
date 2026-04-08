#!/bin/bash
set -e

# get base git directory
usage() {
    echo "Usage: $0 [--dry-run] [--delete] [--help] [--snapshots]"
    echo "  --dryRun dry run the sync process and print log"
    echo "  --delete deletes the local files that are not in backup"
    echo "  --snapshots fetch a specific snapshot from the backup server"
    exit 1
}

DRY_RUN=false
DELETE=false
SNAPSHOTS=false
# parse command line arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --delete)
            DELETE=true
            shift
            ;;
        --snapshots)
            SNAPSHOTS=true
            shift
            ;;
        --help)
            usage
            ;;
        *)
            usage
            ;;
    esac
done

GIT_DIR=$(git rev-parse --show-toplevel)
DATABASE_DIR=${GIT_DIR}/DATABASE
if [ ! -d "${DATABASE_DIR}" ]; then
    echo "Directory ${DATABASE_DIR} does not exist."
    exit 2
fi

#
BACKUP_USER=dev
BACKUP_SERVER=10.4.13.100
BACKUP_SERVER_DIR=DATABASE
# check if BACKUP_SERVER is reachable and exit if not
if ! ping -c 1 ${BACKUP_SERVER} > /dev/null 2>&1; then
    echo "Backup server ${BACKUP_SERVER} is not reachable."
    echo "Make sure you are inside NISER network"
    echo "If inside NISER network, contact kpal"
    exit 3
fi

SSHCERT=$HOME/.ssh/id_dev
if [ ! -f "${SSHCERT}" ]; then
    echo "File ${SSHCERT} does not exist."
    echo "Contact kpal for certificate and copy to ${SSHCERT}"
    echo "and do chmod 600 ${SSHCERT}"
    exit 4
fi

RSYNCFLAGS="--recursive --times --verbose --human-readable --links --stats"

# if DRY_RUN
if [ "${DRY_RUN}" = true ]; then
    RSYNCFLAGS="${RSYNCFLAGS} --dry-run"
fi

# if DELETE
if [ "${DELETE}" = true ]; then
    RSYNCFLAGS="${RSYNCFLAGS} --delete"
fi

if [ "${SNAPSHOTS}" = true ]; then
    # print directories with ssh
    SNAPSHOTS_DIRS=$(ssh -o StrictHostKeyChecking=no -i ${SSHCERT} ${BACKUP_USER}@${BACKUP_SERVER} "ls -d snapshots/*/")

    # Counter for numbering directories
    i=1

    # Print directories with numbers
    echo "Available snapshots:"
    for dir in $SNAPSHOTS_DIRS; do
        echo "$i) $dir"
        DIRS_ARRAY[$i]=$dir
        ((i++))
    done

    # Ask user to choose a number
    read -p "From which snapshot you want to restore? Enter number: " number

    # Validate input
    if [[ -n "${DIRS_ARRAY[$number]}" ]]; then
        BACKUP_SERVER_DIR="${DIRS_ARRAY[$number]}"
        echo "You selected: ${BACKUP_SERVER_DIR}"
    else
        echo "Invalid number!"
        exit 5
    fi
fi

#echo rsync ${RSYNCFLAGS} -e '"ssh -o StrictHostKeyChecking=no -i ${SSHCERT}"' ${BACKUP_USER}@${BACKUP_SERVER}:${BACKUP_SERVER_DIR}/ ${DATABASE_DIR}
rsync ${RSYNCFLAGS} -e "ssh -o StrictHostKeyChecking=no -i ${SSHCERT}" ${BACKUP_USER}@${BACKUP_SERVER}:${BACKUP_SERVER_DIR}/ ${DATABASE_DIR}

# if not DRY-RUN
if [ "${DRY_RUN}" = false ]; then
    echo
    # rm all nisers.db* and move nisers_backup.db to nisers.db
    mv -v ${DATABASE_DIR}/DB/nisers_backup.db ${DATABASE_DIR}/DB/nisers.db && \
    rm -vf ${DATABASE_DIR}/DB/nisers.db-*
    echo "Sync completed"
    echo "Restart flask server to apply changes"
fi
