#!/bin/bash

GIT_DIR=$(git rev-parse --show-toplevel)
SQL_FILE=${GIT_DIR}/DATABASE/DB/nisers.db

# Get the list of tables and iterate over them
sqlite3 $SQL_FILE "SELECT name FROM sqlite_master WHERE type='table';" | while read -r table; do
    echo -n "$table: "
    sqlite3 $SQL_FILE "SELECT COUNT(*) FROM $table;"
done
