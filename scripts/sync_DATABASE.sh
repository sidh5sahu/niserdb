#!/bin/bash
set -e

# get base git directory
usage() {
    echo "Usage: $0 [--dry-run] [--delete] [--help]"
    echo "  --dryRun dry run the sync process and print log"
    echo "  --delete deletes the local files that are not in backup"
    exit 1
}

DRY_RUN=false
DELETE=false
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
# check if BACKUP_SERVER is reachable and exit if not
if ! ping -c 1 ${BACKUP_SERVER} > /dev/null 2>&1; then
    echo "Backup server ${BACKUP_SERVER} is not reachable."
    echo "Make sure you are inside NISER network"
    echo "If inside NISER network, contact kpal"
    exit 4
fi

SSHCERT=$HOME/.ssh/id_dev
if [ ! -f "${SSHCERT}" ]; then
    echo "File ${SSHCERT} does not exist."
    echo "Contact kpal for certificate and copy to ${SSHCERT}"
    echo "and do chmod 600 ${SSHCERT}"
    exit 3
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

#echo rsync ${RSYNCFLAGS} -e '"ssh -o StrictHostKeyChecking=no -i ${SSHCERT}"' ${BACKUP_USER}@${BACKUP_SERVER}:DATABASE/ ${DATABASE_DIR}
rsync ${RSYNCFLAGS} -e "ssh -o StrictHostKeyChecking=no -i ${SSHCERT}" ${BACKUP_USER}@${BACKUP_SERVER}:DATABASE/ ${DATABASE_DIR}
